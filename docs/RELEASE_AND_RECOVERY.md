# P13 release candidate, backup and recovery

Candidate: **1.0.0rc13**, Windows x64 / Python 3.12.3. The PyInstaller portable application and optional Inno Setup installer are **unsigned**. No code-signing identity or publisher authentication is claimed. A Windows warning is not a reason to disable security protections; use a trusted distribution source and inspect its hashes.

## Build and inspect

From a Windows checkout with Python 3.12.3 and Git:

```powershell
.\scripts\build_windows_release.ps1 -SkipInstaller
.\.venv\Scripts\python.exe -B scripts/verify_release.py artifacts/release/ASHER --manifest artifacts/release/release-manifest.json --output artifacts/release/smoke-report.json
```

The build creates an isolated `.venv-release` and installs `requirements-release.lock`. Use `-SkipDependencyInstall` only with an already prepared matching environment. The existing `-UseProjectVenv` remains available for CI. The inventory records the source commit/dirty state, Python/package versions and per-file hashes. This is a repeatable recipe; byte-identical builds across differing Windows/toolchain versions are not established.

Expected outputs:

- `artifacts/release/ASHER-1.0.0rc13-windows-x64.zip`
- `artifacts/release/release-manifest.json` and `SHA256SUMS.txt`
- `artifacts/release/smoke-report.json` after independent verification
- `artifacts/release/ASHER-1.0.0rc13-Setup.exe` only after a successful Inno Setup compile without `-SkipInstaller`

`verify_release.py` rehashes the application tree and launches the actual frozen executable with a temporary profile, empty model cache, offline reasoning and unavailable Ollama endpoint. It verifies deterministic clock/text fallback through the production controller and policy, without opening a microphone. It does not validate physical speech, the entire GUI, or the installer wizard. A successful text smoke cannot override failed session-monitor registration.

To compile the installer, install Inno Setup 6 yourself, make `ISCC.exe` available on PATH, then rerun the build without `-SkipInstaller`. Setup is per-user; uninstall preserves the external ASHER profile. An installer is listed in `SHA256SUMS.txt` only when that invocation successfully compiles it. Stale Setup files from older runs are not certified by a portable-only build.

## Verify downloads

Keep `SHA256SUMS.txt` beside the ZIP, manifest and Setup EXE when present. In that directory:

```powershell
Get-Content .\SHA256SUMS.txt | ForEach-Object {
    $AsherParts = $_ -split '\s+', 2
    if ($AsherParts.Count -ne 2 -or $AsherParts[0] -notmatch '^[a-f0-9]{64}$' -or
        [IO.Path]::GetFileName($AsherParts[1]) -ne $AsherParts[1]) { throw 'Invalid checksum entry' }
    $AsherHash = (Get-FileHash -LiteralPath $AsherParts[1] -Algorithm SHA256).Hash
    if ($AsherHash -ne $AsherParts[0]) { throw "Checksum mismatch: $($AsherParts[1])" }
}
```

A checksum file obtained from the same compromised source is not independent proof of authenticity. The application-tree manifest does not describe private profile data and must never include it.

## Fresh install and optional models

Extract the versioned portable ZIP or use the versioned Setup EXE. Run `ASHER.exe` for the GUI. A source checkout uses `.\install.ps1`, then `.\run_asher.ps1 -Mode headless` or `-Mode ui`. The windowed packaged executable is intended for the GUI; source headless mode requires a terminal.

Missing Ollama/Qwen limits conversation to deterministic/fallback responses. Missing Whisper weights prevents offline speech, while text input remains available. The installer does not pull large models by default; `install.ps1 -PullModel` explicitly requests Qwen. First speech use may download Whisper unless it was pre-cached. The benchmark command below requires cached weights and never downloads them. Windows session monitoring must be available; desktop lock/unavailable state fails closed even in text fallback.

## Preserve a profile before upgrade

Close ASHER first. New profiles normally use `%APPDATA%\ASHER`; an existing legacy `%LOCALAPPDATA%\Asher\asher.db` remains active if a roaming profile does not exist. A custom `ASHER_RUNTIME_DIR` / `--runtime-dir` takes precedence. Confirm the active path before choosing a source; do not assume a newly created roaming folder is your old profile.

From the source checkout, choose a **new** backup directory outside the active profile:

```powershell
$AsherProfile = Join-Path $env:APPDATA 'ASHER' # replace if using legacy/custom profile
$AsherBackup = 'D:\ASHER-private-backup-before-rc13' # must not exist
.\.venv\Scripts\python.exe -B scripts/profile_backup.py backup --source "$AsherProfile" --destination "$AsherBackup"
```

This explicit local utility uses SQLite's backup API, validates integrity, and hashes `asher.db` and the optional `apps.json`. The database contains private memory, preferences, jobs and other SQLite state. The backup is **private and unencrypted**; keep it under your Windows account/disk protection and outside source, installers and GitHub artifacts. Credentials in Windows Credential Manager are not exported. Recordings, models, screenshots and audit files outside SQLite remain in the original profile and are not copied or erased. Copy those separately to private storage if you need a complete profile archive. Inputs over 512 MiB per file and links/reparse points are refused; no partial backup is usable until its manifest exists.

## Restore and roll back

Keep the previous application version and the backup made before upgrade. To recover, close ASHER and restore into a **new** directory:

```powershell
.\.venv\Scripts\python.exe -B scripts/profile_backup.py restore --source "$AsherBackup" --destination 'D:\ASHER-restored-profile'
.\run_asher.ps1 -Mode headless -RuntimeDir 'D:\ASHER-restored-profile'
```

For an actual version rollback, run the previous trusted application version with `--runtime-dir D:\ASHER-restored-profile` instead of opening its upgraded database directly. Check memory/preferences before selecting this as the active profile. Restore validates hashes and SQLite integrity and refuses an existing destination; it does not overwrite your original profile. Keep that original until recovery is confirmed. A newer-schema database is deliberately refused by older application code.

## Measurements and QA deck

```powershell
.\run_tests.ps1
.\.venv\Scripts\python.exe -B scripts/benchmark_release.py soak --seconds 60 --output logs/p13/soak-short.json
.\.venv\Scripts\python.exe -B scripts/benchmark_release.py soak --seconds 28800 --output logs/p13/soak-eight-hours.json
.\.venv\Scripts\python.exe -B scripts/benchmark_release.py voice --microphone --turns 3 --output logs/p13/voice-local.json
```

Use a fresh output filename each time. The soak opens the real Qt window and runs deterministic dry-run jobs in a temporary profile, reporting current-process memory/handles, job timing and event-loop heartbeat. It excludes child-process RAM/VRAM and does not establish a mixed voice/model eight-hour resource budget. Only a completed 28800-second run qualifies as its eight-hour gate. Lock or job failure stops the check.

The opt-in voice measurement records a fixed public clock phrase into memory, uses cached local ASR, executes only that fixed dry-run command and plays local SAPI speech. It retains no recording/transcript. Its first-word software callback is a playback proxy, **not measured acoustic mic-to-speaker latency**. Physical loopback latency and GPU/Whisper/Ollama contention need separate owner/hardware trials. The existing `benchmark_flagship.py` remains the provider microbenchmark.

Before promoting this candidate, use a disposable VM/account: fresh install without models, text command and stop; backup seeded memory/preferences; upgrade and verify data; restore to a new profile and use previous version; uninstall and verify profile retention; inspect UI/WebGL/native fallback at target DPI; exercise lock, mic/PTT/cancel and supported app read-back; complete the long soak and review resource growth. Follow REQ-OPS-01, REQ-OPS-02, REQ-UI-04 and the P13 handoff. No private backup, logs, recordings, `.env` or owner data belongs in a published artifact.

## Troubleshooting

- Missing `ISCC.exe`: portable build only; no installer validation is claimed.
- Artifact inventory refusal: inspect the source allowlist and public dependency assets. Never disable the privacy gate to ship a profile or unknown model.
- Frozen smoke failure: preserve the exit code, check missing hidden imports and session-monitor availability. Do not reinterpret failure as verified UI readiness.
- Process initialization errors or interrupted builds: restore the normal Windows session and rerun checks serially. An interrupted command is not a passing test.
- A failed restore leaves the original profile intact. Choose another new destination after inspecting the failure; no automatic wipe/retry is performed.

Implementation references: [PyInstaller CLI](https://pyinstaller.org/en/stable/usage.html), [Inno application closing behavior](https://jrsoftware.org/ishelp/topic_setup_closeapplications.htm). Inno can ask to close an in-use application during interactive upgrade; save work before proceeding.
