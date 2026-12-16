# Dot-source in a native Windows PowerShell session. Changes only this process.
$AtlasWindowsToolsRoot = Split-Path -Parent $PSScriptRoot
$AtlasWindowsToolsManifest = Get-Content -LiteralPath (Join-Path $AtlasWindowsToolsRoot 'tools\windows-toolchain.json') -Raw | ConvertFrom-Json
$AtlasWindowsNodeDirectory = Join-Path $AtlasWindowsToolsRoot $AtlasWindowsToolsManifest.node.directory
$AtlasWindowsGhDirectory = Join-Path $AtlasWindowsToolsRoot $AtlasWindowsToolsManifest.githubCli.directory
if (-not (Test-Path -LiteralPath (Join-Path $AtlasWindowsNodeDirectory 'node.exe')) -or
    -not (Test-Path -LiteralPath (Join-Path $AtlasWindowsGhDirectory 'gh.exe'))) {
    throw 'Portable Windows tools are missing. See docs/windows-native-validation-2026-12-03.md.'
}
if (-not (Test-Path Variable:AtlasWindowsToolsPreviousPath)) {
    $AtlasWindowsToolsPreviousPath = $env:PATH
}
$env:PATH = "$AtlasWindowsNodeDirectory;$AtlasWindowsGhDirectory;$AtlasWindowsToolsPreviousPath"
if (-not (Test-Path Function:gh)) {
    $wrapperPath = Join-Path $PSScriptRoot 'gh_windows.ps1'
    # Resolve the wrapper once; the closure works after dot-sourcing returns.
    Set-Item -Path Function:gh -Value { & $wrapperPath @args }.GetNewClosure()
    $AtlasWindowsToolsAddedGhFunction = $true
}
