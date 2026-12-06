[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$PullModel,
    [switch]$RestoreSnapshot,
    [string]$PythonExe
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$Model = 'qwen3.5:9b'

function Test-AsherPython([string]$Executable, [string[]]$Prefix = @()) {
    & $Executable @Prefix -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)'
    return $LASTEXITCODE -eq 0
}

$osInfo = Get-CimInstance Win32_OperatingSystem
if ([int]$osInfo.BuildNumber -lt 22000 -or [int]$osInfo.ProductType -ne 1) {
    throw 'ASHER requires Windows 11 (client build 22000 or newer).'
}
Write-Host "[install] Windows 11 compatibility verified (build $($osInfo.BuildNumber))."
$ramGiB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Write-Host "[install] RAM: $ramGiB GiB. Recommended: 16 GB or more."
if ($ramGiB -lt 16) { Write-Warning 'Local 9B model inference may exceed available RAM.' }

$gpuCommand = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($gpuCommand) {
    $gpuInfo = & $gpuCommand.Source --query-gpu=name,memory.total,driver_version --format=csv,noheader
    if ($LASTEXITCODE -eq 0) { Write-Host "[install] NVIDIA GPU / driver: $gpuInfo" }
    else { Write-Warning 'NVIDIA device query failed; CPU fallback remains available.' }
} else { Write-Host '[install] NVIDIA GPU unavailable. Whisper int8 and Ollama CPU fallback remain supported.' }

$PythonPrefix = @()
if (Test-Path -LiteralPath $VenvPython) {
    $SelectedPython = $VenvPython
} elseif ($PythonExe) {
    $SelectedPython = $PythonExe
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $SelectedPython = (Get-Command py).Source
    $PythonPrefix = @('-3.12')
    if (-not (Test-AsherPython $SelectedPython $PythonPrefix)) { $PythonPrefix = @('-3') }
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $SelectedPython = (Get-Command python).Source
} else { throw 'Install Python 3.12+ from python.org, then rerun install.ps1.' }
if (-not (Test-AsherPython $SelectedPython $PythonPrefix)) {
    throw 'Python 3.12+ is required. Existing environments are preserved; use a fresh checkout or -PythonExe.'
}
Write-Host '[install] Python 3.12+ verified.'

# Validate local model prerequisites before changing the Python environment.
$ollamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
$tags = $null
if ($ollamaCommand) {
    try { $tags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 10 }
    catch { Write-Warning 'Local Ollama is unavailable. Deterministic text fallback remains available.' }
} else { Write-Warning 'Ollama is not installed. Deterministic text fallback remains available.' }
if ($PullModel -and -not $CheckOnly) {
    if (-not $ollamaCommand -or $null -eq $tags) { throw 'Start installed Ollama before requesting a model download.' }
}
if ($Model -notin @($tags.models | ForEach-Object { $_.name })) {
    if (-not $PullModel -or $CheckOnly) {
        Write-Warning 'qwen3.5:9b is missing. Reasoning is limited to text fallback; optionally run install.ps1 -PullModel.'
    } else {
    $savedOllamaHost = $env:OLLAMA_HOST
    try {
        $env:OLLAMA_HOST = '127.0.0.1:11434'
        & $ollamaCommand.Source pull $Model
        if ($LASTEXITCODE -ne 0) { throw 'Ollama model download failed.' }
    } finally {
        if ($null -eq $savedOllamaHost) { Remove-Item Env:OLLAMA_HOST -ErrorAction SilentlyContinue }
        else { $env:OLLAMA_HOST = $savedOllamaHost }
    }
    $tags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 10
    if ($Model -notin @($tags.models | ForEach-Object { $_.name })) { throw 'Ollama model verification failed after download.' }
    }
}
if ($Model -in @($tags.models | ForEach-Object { $_.name })) { Write-Host "[install] Local Ollama and $Model verified." }
if ($CheckOnly) { Write-Host '[install] Prerequisite checks passed; no packages or models were installed.'; return }

if (-not (Test-Path -LiteralPath $VenvPython)) {
    & $SelectedPython @PythonPrefix -m venv (Join-Path $ProjectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$RequirementsFile = if ($RestoreSnapshot) { 'requirements-restore.lock' } else { 'requirements.txt' }
if ($RestoreSnapshot) {
    & $VenvPython -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3,12) else 1)'
    if ($LASTEXITCODE -ne 0) { throw 'The captured restore snapshot requires Python 3.12. Use a fresh Python 3.12 environment.' }
}
& $VenvPython -m pip install --disable-pip-version-check -r (Join-Path $ProjectRoot $RequirementsFile)
if ($LASTEXITCODE -ne 0) { throw 'Pinned dependency installation failed. Review the pip output above.' }
& $VenvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency consistency check failed.' }
Push-Location -LiteralPath $ProjectRoot
try {
    $CudaProbe = @'
from asher.voice.transcription import _default_cuda_probe
print('[install] CTranslate2 CUDA device available:', _default_cuda_probe())
'@
    $CudaProbe | & $VenvPython -B -
    if ($LASTEXITCODE -ne 0) { throw 'Speech runtime device probe failed.' }
} finally { Pop-Location }
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot '.env'))) {
    Copy-Item -LiteralPath (Join-Path $ProjectRoot '.env.example') -Destination (Join-Path $ProjectRoot '.env')
}
Write-Host '[install] Completed. Run .\run_tests.ps1, then .\run_asher.ps1 -Mode ui.' -ForegroundColor Green
