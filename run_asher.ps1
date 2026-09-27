[CmdletBinding()]
param(
    [ValidateSet('ui', 'headless', 'text', 'voice')]
    [string]$Mode = 'ui',
    [switch]$Live,
    [string]$RuntimeDir
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw 'The project environment is missing. Run .\install.ps1 first.'
}

$EntryMode = if ($Mode -eq 'headless') { 'text' } else { $Mode }
$arguments = @('-B', (Join-Path $ProjectRoot 'main.py'), "--$EntryMode")
if ($Live) { $arguments += '--live' }
if ($RuntimeDir) { $arguments += @('--runtime-dir', $RuntimeDir) }
$LogDirectory = Join-Path $ProjectRoot 'logs'
New-Item -ItemType Directory -Path $LogDirectory -Force | Out-Null
$LogFile = Join-Path $LogDirectory ("launcher-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
function Write-LauncherLog([string]$Message) {
    $line = "{0} [launcher] {1}" -f (Get-Date -Format 'o'), $Message
    Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}
# Persist lifecycle metadata only. Conversation, credentials, and audio output
# stay out of the launcher log; application auditing retains its own policy.
$savedDryRun = $env:ASHER_DRY_RUN
$ProcessExit = 1
Push-Location -LiteralPath $ProjectRoot
try {
    $env:ASHER_DRY_RUN = if ($Live) { 'false' } else { 'true' }
    Write-LauncherLog "Starting mode=$Mode live=$([bool]$Live)."
    & $VenvPython @arguments
    $ProcessExit = $LASTEXITCODE
    Write-LauncherLog "Exited code=$ProcessExit."
} catch {
    Write-LauncherLog 'Startup failed. Inspect the console error; no successful launch is claimed.'
    throw
} finally {
    Pop-Location
    if ($null -eq $savedDryRun) { Remove-Item Env:ASHER_DRY_RUN -ErrorAction SilentlyContinue }
    else { $env:ASHER_DRY_RUN = $savedDryRun }
}
exit $ProcessExit


