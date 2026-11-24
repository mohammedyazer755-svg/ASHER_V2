[CmdletBinding()]
param(
    [switch]$Fast
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $ProjectRoot
$VenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw 'The project environment is missing. Run .\install.ps1 first.'
}

# Keep the verification command hermetic even when a developer has live
# provider variables in their interactive shell.  Values are restored before
# returning so this script never changes the caller's environment.
$savedDryRun = $env:ASHER_DRY_RUN
$savedOpenAi = $env:OPENAI_API_KEY
$savedCredentialStore = $env:ASHER_CREDENTIAL_STORE
$savedRemoteOllama = $env:ASHER_ALLOW_REMOTE_OLLAMA
$savedQtPlatform = $env:QT_QPA_PLATFORM
$savedDotenvDisabled = $env:PYTHON_DOTENV_DISABLED
$savedSharedVoice = $env:ASHER_SHARED_VOICE
try {
    $env:ASHER_DRY_RUN = 'true'
    # CLI diagnostic tests also call load_dotenv(). Keep private launch
    # settings and credentials outside the test process configuration.
    $env:PYTHON_DOTENV_DISABLED = '1'
    $env:ASHER_SHARED_VOICE = '0'
    Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:ASHER_CREDENTIAL_STORE -ErrorAction SilentlyContinue
    Remove-Item Env:ASHER_ALLOW_REMOTE_OLLAMA -ErrorAction SilentlyContinue
    if (-not $env:QT_QPA_PLATFORM) { $env:QT_QPA_PLATFORM = 'offscreen' }

    Write-Host 'Running syntax/import checks...' -ForegroundColor Cyan
    & $VenvPython -B -m compileall -q asher main.py
    if ($LASTEXITCODE -ne 0) { throw 'Python syntax compilation failed.' }

    Write-Host 'Running the complete unittest suite...' -ForegroundColor Cyan
    & $VenvPython -B -m unittest discover -s tests -p 'test_*.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'The unittest suite failed.' }

    if (-not $Fast) {
        Write-Host 'Running the deterministic legacy voice smoke test...' -ForegroundColor Cyan
        & $VenvPython -B test_voice_accuracy.py
        if ($LASTEXITCODE -ne 0) { throw 'The voice accuracy smoke test failed.' }
    }
} finally {
    if ($null -eq $savedDryRun) { Remove-Item Env:ASHER_DRY_RUN -ErrorAction SilentlyContinue } else { $env:ASHER_DRY_RUN = $savedDryRun }
    if ($null -eq $savedOpenAi) { Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue } else { $env:OPENAI_API_KEY = $savedOpenAi }
    if ($null -eq $savedCredentialStore) { Remove-Item Env:ASHER_CREDENTIAL_STORE -ErrorAction SilentlyContinue } else { $env:ASHER_CREDENTIAL_STORE = $savedCredentialStore }
    if ($null -eq $savedRemoteOllama) { Remove-Item Env:ASHER_ALLOW_REMOTE_OLLAMA -ErrorAction SilentlyContinue } else { $env:ASHER_ALLOW_REMOTE_OLLAMA = $savedRemoteOllama }
    if ($null -eq $savedQtPlatform) { Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue } else { $env:QT_QPA_PLATFORM = $savedQtPlatform }
    if ($null -eq $savedDotenvDisabled) { Remove-Item Env:PYTHON_DOTENV_DISABLED -ErrorAction SilentlyContinue } else { $env:PYTHON_DOTENV_DISABLED = $savedDotenvDisabled }
    if ($null -eq $savedSharedVoice) { Remove-Item Env:ASHER_SHARED_VOICE -ErrorAction SilentlyContinue } else { $env:ASHER_SHARED_VOICE = $savedSharedVoice }
}

Write-Host 'All requested checks completed.' -ForegroundColor Green
