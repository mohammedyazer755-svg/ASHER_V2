[CmdletBinding()]
param([switch]$Online)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'The ASHER Python environment is missing.' }
$env:ASHER_START_IN_COMMAND_CENTER = '1'
# Existing shared-microphone mode grants limited public computer capabilities;
# it never claims speaker identity or bypasses private-action authentication.
$env:ASHER_SHARED_VOICE = '1'
$env:ASHER_PRELOAD_VOICE = '1'
$env:ASHER_START_LISTENING = '1'
if ($Online) {
    $provider = & $python -B -c "from dotenv import load_dotenv; load_dotenv('.env'); from asher.config import AsherConfig; c=AsherConfig.load(); print(c.cloud_provider) if c.cloud_reasoning_configured else None; raise SystemExit(0 if c.cloud_reasoning_configured else 1)"
    if ($LASTEXITCODE -ne 0) { throw 'The selected provider key is missing from .env. For Gemini use ASHER_CLOUD_PROVIDER=gemini and GEMINI_API_KEY. See ONLINE_SETUP.md.' }
    $env:ASHER_CLOUD_PROVIDER = $provider.Trim()
    $env:ASHER_REASONING_MODE = 'cloud_first'
    $env:ASHER_ALLOW_CLOUD_REASONING = 'true'
    Write-Host "Online reasoning: $provider."
} else {
    $env:ASHER_REASONING_MODE = 'offline_only'
    $env:ASHER_ALLOW_CLOUD_REASONING = 'false'
    Write-Host 'Local reasoning: Ollama. No cloud key is required.'
}
Write-Host 'Starting ASHER live. Stop: Ctrl+Shift+Space. Esc leaves fullscreen; a second Esc opens the workspace.'
& (Join-Path $PSScriptRoot 'run_asher.ps1') -Mode ui -Live
exit $LASTEXITCODE
