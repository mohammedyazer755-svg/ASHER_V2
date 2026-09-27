[CmdletBinding()]
param([switch]$ML)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$AsherPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $AsherPython)) {
    Write-Host 'Creating .venv with Python 3.12. Your system Python will not be changed.'
    & py -3.12 -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12, then run setup_release.ps1 again.' }
}
& $AsherPython -c 'import sys; print(sys.executable); assert sys.version_info >= (3,11), "Python 3.11+ required"'
if ($LASTEXITCODE -ne 0) { throw 'Existing project Python is unsupported. Preserve it and use a fresh extracted folder.' }
& $AsherPython -m pip install -r requirements-core.txt -r requirements-optional.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Review the pip error above; no success is claimed.' }
if ($ML) {
    # Preserve working CUDA Torch/torchaudio rather than replacing them silently.
    & $AsherPython -c 'import torch, torchaudio; print(torch.__version__, torchaudio.__version__, torch.cuda.is_available())'
    if ($LASTEXITCODE -ne 0) { throw 'Install a matching Torch/torchaudio pair for your GPU first. Existing GPU packages were not replaced.' }
    & $AsherPython -m pip install speechbrain scikit-learn
    if ($LASTEXITCODE -ne 0) { throw 'ML dependency installation failed.' }
}
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
& $AsherPython check_asher.py
Write-Host 'Setup finished. Review preflight output above. Run .\run_asher.ps1 -Mode ui for preview, or add -Live for supported actions.' -ForegroundColor Green
