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
if ($Online) {
    & $python -B -c "from dotenv import load_dotenv; load_dotenv('.env'); from asher.security.secrets import groq_key; raise SystemExit(0 if groq_key() else 1)"
    if ($LASTEXITCODE -ne 0) { throw 'Add your Groq key to GROQ_API_KEY in .env or run scripts\configure_cloud_key.py. See ONLINE_SETUP.md. Local mode needs no key.' }
    $env:ASHER_CLOUD_PROVIDER = 'groq'
    $env:ASHER_REASONING_MODE = 'cloud_first'
    $env:ASHER_ALLOW_CLOUD_REASONING = 'true'
    Write-Host 'Online reasoning: Groq. Local speech and existing action approvals remain in use.'
} else {
    $env:ASHER_REASONING_MODE = 'offline_only'
    $env:ASHER_ALLOW_CLOUD_REASONING = 'false'
    Write-Host 'Local reasoning: Ollama. No cloud key is required.'
}
Write-Host 'Starting ASHER live. Stop: Ctrl+Shift+Space. Esc leaves fullscreen; a second Esc opens the workspace.'
& (Join-Path $PSScriptRoot 'run_asher.ps1') -Mode ui -Live
exit $LASTEXITCODE
