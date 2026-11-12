[CmdletBinding()]
param(
    [switch]$SkipDependencyInstall,
    [switch]$SkipInstaller,
    [switch]$UseProjectVenv
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if ($env:OS -ne 'Windows_NT') { throw 'The standalone ASHER release can only be built on Windows.' }
$ReleaseVenv = Join-Path $ProjectRoot '.venv-release'
$Python = if ($UseProjectVenv) {
    Join-Path $ProjectRoot '.venv\Scripts\python.exe'
} else {
    Join-Path $ReleaseVenv 'Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $Python)) {
    if ($UseProjectVenv) { throw 'The project .venv is missing. Run .\install.ps1 first.' }
    Write-Host '[build] Creating isolated release environment.'
    & python -m venv $ReleaseVenv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv-release.' }
}
$ArtifactsRoot = Join-Path $ProjectRoot 'artifacts'
$BuildRoot = Join-Path $ArtifactsRoot 'build\windows'
$ReleaseRoot = Join-Path $ArtifactsRoot 'release'
$ReleaseMetadata = Get-Content -LiteralPath (Join-Path $ProjectRoot 'release.json') -Raw | ConvertFrom-Json
if ($ReleaseMetadata.version -notmatch '^\d+\.\d+\.\d+rc\d+$') { throw 'Invalid candidate version.' }
$DistOutput = Join-Path $BuildRoot 'pyinstaller-dist'
$WorkOutput = Join-Path $BuildRoot 'pyinstaller-work'
$AppOutput = Join-Path $ReleaseRoot 'ASHER'
$ZipOutput = Join-Path $ReleaseRoot ("ASHER-{0}-windows-x64.zip" -f $ReleaseMetadata.version)

$resolvedBuildRoot = [IO.Path]::GetFullPath($BuildRoot)
$resolvedArtifactsRoot = [IO.Path]::GetFullPath($ArtifactsRoot)
if (-not $resolvedBuildRoot.StartsWith($resolvedArtifactsRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Refusing to clean a PyInstaller output path outside artifacts/.'
}
New-Item -ItemType Directory -Force -Path $BuildRoot, $ReleaseRoot | Out-Null
foreach ($candidatePath in @($DistOutput, $WorkOutput, $AppOutput)) {
    $absoluteCandidate = [IO.Path]::GetFullPath($candidatePath)
    if (-not $absoluteCandidate.StartsWith($resolvedArtifactsRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe output path.' }
    if ((Test-Path -LiteralPath $candidatePath) -and ((Get-Item -LiteralPath $candidatePath).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Refusing to clean a linked output directory.' }
}
if (Test-Path -LiteralPath $DistOutput) { Remove-Item -LiteralPath $DistOutput -Recurse -Force }
if (Test-Path -LiteralPath $WorkOutput) { Remove-Item -LiteralPath $WorkOutput -Recurse -Force }
if (Test-Path -LiteralPath $AppOutput) { Remove-Item -LiteralPath $AppOutput -Recurse -Force }
if (Test-Path -LiteralPath $ZipOutput) { Remove-Item -LiteralPath $ZipOutput -Force }

$version = & $Python -c 'import sys; print(sys.version_info.major, sys.version_info.minor); raise SystemExit(0 if sys.version_info >= (3, 12) else 1)'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 or newer is required for the Windows package.' }
Write-Host "[build] Python $version"
if (-not $SkipDependencyInstall) {
    & $Python -m pip install --disable-pip-version-check -r (Join-Path $ProjectRoot 'requirements-release.lock')
    if ($LASTEXITCODE -ne 0) { throw 'Application dependency installation failed in the release environment.' }
}
& $Python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'The packaging environment has inconsistent dependencies.' }

$Arguments = @(
    '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed',
    '--name', 'ASHER', '--icon', (Join-Path $ProjectRoot 'assets\asher.ico'),
    '--distpath', $DistOutput, '--workpath', $WorkOutput, '--specpath', $BuildRoot,
    '--contents-directory', '_internal',
    '--collect-all', 'faster_whisper', '--collect-all', 'ctranslate2',
    '--collect-data', 'openwakeword',
    '--hidden-import', 'sounddevice', '--hidden-import', 'openwakeword.model',
    '--hidden-import', 'PySide6.QtWebEngineCore', '--hidden-import', 'PySide6.QtWebEngineWidgets',
    '--hidden-import', 'PySide6.QtWebChannel',
    '--hidden-import', 'winrt.windows.security.credentials.ui',
    '--hidden-import', 'sklearn.preprocessing', '--hidden-import', 'sklearn.linear_model',
    '--add-data', "$(Join-Path $ProjectRoot 'assets\asher.ico');assets",
    '--add-data', "$(Join-Path $ProjectRoot 'release.json');.",
    '--add-data', "$(Join-Path $ProjectRoot 'data\apps.json');data",
    '--add-data', "$(Join-Path $ProjectRoot 'asher\ui\web_chat');asher\ui\web_chat",
    '--add-data', "$(Join-Path $ProjectRoot 'asher\ui\web_orb');asher\ui\web_orb",
    '--add-data', "$(Join-Path $ProjectRoot 'asher\ui\home_companion');asher\ui\home_companion",
    (Join-Path $ProjectRoot 'main.py')
)
Write-Host '[build] Bundling Python, QtWebEngine, Faster-Whisper, CUDA runtime wheels, and local UI assets.'
Push-Location -LiteralPath $ProjectRoot
try {
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed to build the ASHER application.' }
} finally { Pop-Location }

$BuiltApp = Join-Path $DistOutput 'ASHER'
if (-not (Test-Path -LiteralPath (Join-Path $BuiltApp 'ASHER.exe'))) { throw 'PyInstaller output is missing ASHER.exe.' }
Copy-Item -LiteralPath $BuiltApp -Destination $AppOutput -Recurse
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'README.md') -Destination $AppOutput
New-Item -ItemType Directory -Force -Path (Join-Path $AppOutput 'docs') | Out-Null
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'docs\RELEASE_AND_RECOVERY.md') -Destination (Join-Path $AppOutput 'docs')
if (Test-Path -LiteralPath (Join-Path $ProjectRoot 'LICENSE')) {
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'LICENSE') -Destination $AppOutput
}
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'release.json') -Destination $AppOutput
& $Python -B (Join-Path $PSScriptRoot 'release_inventory.py') $AppOutput --output (Join-Path $ReleaseRoot 'release-manifest.json')
if ($LASTEXITCODE -ne 0) { throw 'Artifact privacy/integrity inventory failed; no archive or installer is approved.' }
Compress-Archive -Path (Join-Path $AppOutput '*') -DestinationPath $ZipOutput -CompressionLevel Optimal
Write-Host "[build] Portable distribution: $ZipOutput"

$InstallerOutput = $null
if (-not $SkipInstaller) {
    $Compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($Compiler) {
        & $Compiler.Source "/DProductVersion=$($ReleaseMetadata.installer_version)" "/DCandidateVersion=$($ReleaseMetadata.version)" (Join-Path $PSScriptRoot 'installer.iss')
        if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed to compile the installer.' }
        $InstallerOutput = Join-Path $ReleaseRoot ("ASHER-{0}-Setup.exe" -f $ReleaseMetadata.version)
        if (-not (Test-Path -LiteralPath $InstallerOutput)) { throw 'Inno Setup output is missing.' }
        Write-Host "[build] Inno Setup installer created under $ReleaseRoot"
    } else {
        Write-Warning 'ISCC.exe is not installed; the portable ZIP is ready. Install Inno Setup 6 and rerun without -SkipInstaller for the optional installer.'
    }
}
$ChecksumLines = @()
$ChecksumArtifacts = @($ZipOutput, (Join-Path $ReleaseRoot 'release-manifest.json'))
if ($InstallerOutput) { $ChecksumArtifacts += $InstallerOutput }
foreach ($artifact in $ChecksumArtifacts) {
    $ChecksumLines += "{0}  {1}" -f (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant(), (Split-Path -Leaf $artifact)
}
$ChecksumLines | Set-Content -LiteralPath (Join-Path $ReleaseRoot 'SHA256SUMS.txt') -Encoding ascii
