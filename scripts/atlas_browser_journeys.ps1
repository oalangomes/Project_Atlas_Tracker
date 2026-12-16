param(
    [Parameter(Mandatory)][uri]$Lab,
    [Parameter(Mandatory)][string]$Chromium,
    [Parameter(Mandatory)][string]$Output
)

$ErrorActionPreference = 'Stop'
if ($Lab.Scheme -ne 'http' -or $Lab.Host -ne '127.0.0.1') { throw 'Use the isolated loopback server' }
$profileDir = [System.IO.Directory]::CreateTempSubdirectory('atlas-perf-browser-').FullName
$browser = Start-Process -FilePath $Chromium -ArgumentList @(
    '--headless', '--disable-gpu', '--disable-background-networking', '--no-first-run',
    '--no-proxy-server', '--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"',
    '--remote-debugging-port=0', "--user-data-dir=`"$profileDir`"", 'about:blank'
) -WindowStyle Hidden -PassThru
$socket = [System.Net.WebSockets.ClientWebSocket]::new()
$sequence = 0

function Invoke-DevTools([string]$Method, [hashtable]$Parameters) {
    $script:sequence += 1
    $commandId = $script:sequence
    $context = [System.Threading.CancellationTokenSource]::new([TimeSpan]::FromSeconds(100))
    try {
        $message = @{id = $commandId; method = $Method; params = $Parameters} | ConvertTo-Json -Compress -Depth 6
        $bytes = [Text.Encoding]::UTF8.GetBytes($message)
        $null = $socket.SendAsync([ArraySegment[byte]]::new($bytes), 'Text', $true, $context.Token).GetAwaiter().GetResult()
        do {
            $text = [System.IO.MemoryStream]::new()
            try {
                $buffer = [byte[]]::new(32768)
                do {
                    $frame = $socket.ReceiveAsync([ArraySegment[byte]]::new($buffer), $context.Token).GetAwaiter().GetResult()
                    if ($frame.MessageType -eq 'Close') { throw 'Chromium closed DevTools during a measurement' }
                    $text.Write($buffer, 0, $frame.Count)
                } until ($frame.EndOfMessage)
                $reply = [Text.Encoding]::UTF8.GetString($text.ToArray()) | ConvertFrom-Json
            } finally { $text.Dispose() }
        } until ($reply.id -eq $commandId)
        if ($reply.error) { throw ($reply.error | ConvertTo-Json -Compress) }
        return $reply.result
    } finally { $context.Dispose() }
}

function Invoke-Page([string]$Expression) {
    $value = Invoke-DevTools 'Runtime.evaluate' @{ expression = $Expression; awaitPromise = $true; returnByValue = $true }
    if ($value.exceptionDetails) { throw $value.exceptionDetails.exception.description }
    return $value.result.value
}

try {
    $portFile = Join-Path $profileDir 'DevToolsActivePort'
    $until = [DateTime]::UtcNow.AddSeconds(15)
    while (!(Test-Path -LiteralPath $portFile)) {
        if ([DateTime]::UtcNow -ge $until) { throw 'Chromium did not publish the DevTools port' }
        Start-Sleep -Milliseconds 75
    }
    $devtoolsPort = (Get-Content -LiteralPath $portFile)[0]
    $pages = Invoke-RestMethod -Uri "http://127.0.0.1:$devtoolsPort/json/list"
    $page = $pages | Where-Object type -eq 'page' | Select-Object -First 1
    $null = $socket.ConnectAsync([uri]$page.webSocketDebuggerUrl, [System.Threading.CancellationToken]::None).GetAwaiter().GetResult()
    $url = [UriBuilder]::new($Lab)
    $url.Query = 'atlas_perf=1'
    Invoke-DevTools 'Page.navigate' @{url = $url.Uri.AbsoluteUri} | Out-Null
    Start-Sleep -Milliseconds 100
    $observe = @'
async (selector = null) => {
  let content = document.querySelector('#content');
  for (let attempt = 0; !content && attempt < 100; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 50));
    content = document.querySelector('#content');
  }
  if (!content) throw new Error(`Atlas content not ready at ${location.href}`);
  const before = content.querySelector('h1')?.textContent;
  const start = selector ? performance.now() : 0;
  if (selector) {
    const action = document.querySelector(selector);
    if (!action) throw new Error(`Missing Atlas UI action: ${selector}`);
    action.click();
  }
  while (performance.now() - start < 55000) {
    const title = content.querySelector('h1')?.textContent;
    if (title && (!selector || title !== before) && content.innerText.trim().length > 150) {
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const resources = performance.getEntriesByType('resource').filter(r => {
        const url = new URL(r.name);
        return url.origin === location.origin && url.pathname.startsWith('/api/') && r.startTime >= start;
      }).map(r => ({path: new URL(r.name).pathname, firstByteMs: r.responseStart - start,
        completeMs: r.responseEnd - start, durationMs: r.duration, bytes: r.decodedBodySize,
        backendMs: r.serverTiming.find(item => item.name === 'atlas')?.duration ?? null}));
      return {title, usefulMs: performance.now() - start, resources};
    }
    await new Promise(resolve => setTimeout(resolve, 35));
  }
  throw new Error(`Atlas render timed out: ${selector ?? 'initial load'} (${content.innerText.slice(0, 150)})`);
}
'@
    $results = [ordered]@{}
    $journeys = [ordered]@{opening = ''; squad = "'#atlasSidebar button[data-route=squad]'"
        analysis = "'#atlasSidebar button[data-route=analysis]'"; squad_return = "'#atlasSidebar button[data-route=squad]'"
        player = "'#content button[data-player]'"}
    foreach ($journey in $journeys.GetEnumerator()) {
        try { $results[$journey.Key] = Invoke-Page "($observe)($($journey.Value))" }
        catch { $results[$journey.Key] = @{error = $_.Exception.Message} }
        $results | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $Output -Encoding utf8
    }
    $results.atlas = Invoke-Page "typeof atlasPerf !== 'undefined' ? JSON.parse(atlasPerf.export()) : null"
    $results | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Output -Encoding utf8
} finally {
    $socket.Dispose()
    if (!$browser.HasExited) { Stop-Process -Id $browser.Id -ErrorAction SilentlyContinue }
}
