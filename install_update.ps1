[CmdletBinding()]
param([string]$Target = 'D:\VOICE AI')
$ErrorActionPreference = 'Stop'
$AsherSource = $PSScriptRoot
$AsherTarget = [IO.Path]::GetFullPath($Target)
if ($AsherSource.TrimEnd('\') -eq $AsherTarget.TrimEnd('\')) { throw 'Extract the release separately before installing it into your existing project.' }
if (-not (Test-Path -LiteralPath (Join-Path $AsherTarget 'asher\voice\runtime.py'))) { throw 'Target does not look like your existing ASHER repository. Check -Target.' }
if (-not (Test-Path -LiteralPath (Join-Path $AsherTarget '.venv\Scripts\python.exe'))) { throw 'Existing project .venv is missing. Use setup_release.ps1 in the extracted folder instead.' }
Write-Host 'Close ASHER and its microphone session before continuing.' -ForegroundColor Yellow
$AsherBackup = $AsherTarget.TrimEnd('\') + '.backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
# Code/data backup. Existing .venv remains in place and is never replaced.
& robocopy $AsherTarget $AsherBackup /E /XD .venv .git __pycache__ /XF *.pyc /R:1 /W:1 /NFL /NDL /NJH /NJS
if ($LASTEXITCODE -ge 8) { throw 'Backup failed; update was not installed.' }
# Preserve local secrets, history, preferences, data mappings and runtime artifacts.
& robocopy $AsherSource $AsherTarget /E /XD .venv .git __pycache__ data upload /XF .env history.json memory.json *.pyc /R:1 /W:1 /NFL /NDL /NJH /NJS
if ($LASTEXITCODE -ge 8) { throw ('Copy failed. Your backup is at ' + $AsherBackup) }
Write-Host ('Updated source. Backup: ' + $AsherBackup) -ForegroundColor Green
Write-Host 'Your .venv, .env, data mappings, AppData/Asher and raw recordings were preserved.'
Write-Host ('Next: cd "' + $AsherTarget + '"')
Write-Host '.\.venv\Scripts\python.exe check_asher.py --ollama'
Write-Host 'Run SETUP_BRAIN.cmd once, then START_ASHER_SHARED.cmd.'
