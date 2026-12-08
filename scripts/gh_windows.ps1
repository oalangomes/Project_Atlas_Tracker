# Reuse Windows Git Credential Manager without writing a token or changing auth.
$ErrorActionPreference = 'Stop'
$ghArguments = @($args)
$repoRoot = Split-Path -Parent $PSScriptRoot
$manifest = Get-Content -LiteralPath (Join-Path $repoRoot 'tools\windows-toolchain.json') -Raw | ConvertFrom-Json
$ghExe = Join-Path (Join-Path $repoRoot $manifest.githubCli.directory) 'gh.exe'
if (-not (Test-Path -LiteralPath $ghExe)) { throw 'Portable GitHub CLI is not installed.' }

$names = @('GH_TOKEN', 'GH_CONFIG_DIR', 'GH_PROMPT_DISABLED', 'GIT_TERMINAL_PROMPT', 'GCM_INTERACTIVE', 'GCM_GUI_PROMPT')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$credentialLines = $null
$credentialFields = @{}
$exitCode = 1
$localCommand = $ghArguments.Count -eq 0 -or $ghArguments[0] -in @('--version', '--help', 'version', 'help', 'completion')
try {
    # gh cannot change the shared CLI configuration, even if a command saves state.
    $env:GH_CONFIG_DIR = Join-Path $repoRoot '.tools\windows\gh-config'
    $env:GH_PROMPT_DISABLED = '1'
    if (-not $localCommand -and -not $env:GH_TOKEN -and -not $env:GITHUB_TOKEN) {
        $env:GIT_TERMINAL_PROMPT = '0'
        $env:GCM_INTERACTIVE = 'never'
        $env:GCM_GUI_PROMPT = '0'
        $gitExe = (Get-Command git.exe -ErrorAction Stop).Source
        # Capture stdout in memory: git credential fill includes the secret.
        $credentialLines = @("protocol=https`nhost=github.com`n`n" | & $gitExe credential fill 2>$null)
        if ($LASTEXITCODE -ne 0) {
            throw 'The existing Windows GitHub credential is unavailable in this user context. No login was attempted.'
        }
        foreach ($line in $credentialLines) {
            $parts = $line.Split([char[]]'=', [int]2)
            if ($parts.Count -eq 2) { $credentialFields[$parts[0]] = $parts[1] }
        }
        if (-not $credentialFields['password']) { throw 'Git Credential Manager returned no GitHub token.' }
        $env:GH_TOKEN = $credentialFields['password']
    }
    # Windows PowerShell 5.1 maps native stderr to error records. Forward them
    # while preserving gh's exit status and still running the finally block.
    $ErrorActionPreference = 'Continue'
    & $ghExe @ghArguments
    $exitCode = $LASTEXITCODE
} finally {
    # Restore the caller environment on success and error; never persist the token.
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
    $credentialLines = $null
    $credentialFields.Clear()
}
exit $exitCode
