[CmdletBinding()]
param([switch]$Online, [switch]$Local, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'The ASHER Python environment is missing.' }
if ($Online -and $Local) { throw 'Choose either -Online or -Local.' }
$env:ASHER_START_IN_COMMAND_CENTER = '1'
# Existing shared-microphone mode grants limited public computer capabilities;
# it never claims speaker identity or bypasses private-action authentication.
$env:ASHER_SHARED_VOICE = '1'
$env:ASHER_PRELOAD_VOICE = '1'
$env:ASHER_START_LISTENING = '1'
if ($Local) {
    $env:ASHER_REASONING_MODE = 'offline_only'
    $env:ASHER_ALLOW_CLOUD_REASONING = 'false'
} elseif ($Online) {
    $env:ASHER_REASONING_MODE = 'cloud_first'
    $env:ASHER_ALLOW_CLOUD_REASONING = 'true'
}
$settings = & $python -B -c "from dotenv import load_dotenv; load_dotenv('.env'); from asher.config import AsherConfig; import json; c=AsherConfig.load(); print(json.dumps({'provider':c.cloud_provider,'configured':c.cloud_reasoning_configured,'mode':c.reasoning_mode,'approved':c.allow_cloud_reasoning}))"
if ($LASTEXITCODE -ne 0) { throw 'ASHER configuration could not be loaded. Check the non-secret settings in .env.' }
$settings = $settings | ConvertFrom-Json
if ($settings.approved -and $settings.mode -ne 'offline_only') {
    if (-not $settings.configured) { throw 'The selected provider key is missing from .env. See ONLINE_SETUP.md.' }
    $env:ASHER_CLOUD_PROVIDER = $settings.provider
    Write-Host "Reasoning mode $($settings.mode) using $($settings.provider)."
} else {
    Write-Host 'Local reasoning uses Ollama.'
}
if ($CheckOnly) { return }
Write-Host 'Starting ASHER live. Stop: Ctrl+Shift+Space. Esc leaves fullscreen; a second Esc opens the workspace.'
& (Join-Path $PSScriptRoot 'run_asher.ps1') -Mode ui -Live
exit $LASTEXITCODE
