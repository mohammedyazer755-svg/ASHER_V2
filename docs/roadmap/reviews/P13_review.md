# Independent review — P13: Release engineering, performance and installer

**Verdict: FAIL — release packaging gate fails on `silero_vad_v6.onnx`, changes are uncommitted, and required docs/live release gates are incomplete.**

Review date: 2026-11-12 (Asia/Calcutta). Reviewer: Antigravity.  
Mode: Read-only audit; production source and scripts were not modified during review.

---

## Reviewed revision and working-tree evidence

- **Worktree:** `D:\VOICE AI-P13` on branch `feature/p13-release-quality`.
- **HEAD commit:** `bba69ce` (still P12 baseline `bba69ce83d6902263b610c144a04d578502392aa`; zero P13 commits).
- **Remote branch:** `git ls-remote --heads origin '*p13*'` returned empty.
- **Working-tree state (`git status --short`):** uncommitted work only:
  - **Modified (8 files, `git diff --stat`: +89 / -25):** `.github/workflows/ci.yml`, `asher/brain/routing.py`, `asher/config.py`, `install.ps1`, `main.py`, `scripts/build_windows_release.ps1`, `scripts/installer.iss`, `tests/test_release_quality.py`.
  - **Untracked (8 files):** `asher/release.py`, `release.json`, `requirements-release.lock`, `scripts/benchmark_release.py`, `scripts/profile_backup.py`, `scripts/release_inventory.py`, `scripts/verify_release.py`, `tests/test_release_candidate.py`.
- **`docs/roadmap/handoffs/P13.md`:** absent (`False`).
- **Pre-existing build/test logs observed in `logs/p13/`:**
  - `logs/p13/build-stderr.txt` (from 2026-11-12 20:18) recorded a prior aborted PyInstaller run (`SubprocessDiedError`, exit `1073807364`).
  - `logs/p13/tests-stderr.txt` recorded earlier `PowerShellReleaseTests` failures and ended mid-suite.

---

## Independent verification executed

All commands below were executed on the Windows 11 host (`build 26300`) in `D:\VOICE AI-P13`:

| Check / Command | Exit | Observed Result |
| --- | :---: | --- |
| `.\.venv\Scripts\python.exe -B -m unittest tests.test_release_candidate tests.test_release_quality tests.test_distribution tests.test_release -v` | **0** | 29 tests passed in 9.988 s. |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` | **0** | 683 tests passed in 171.669 s + legacy offline voice-accuracy smoke passed. |
| Offscreen CI Qt/WebEngine smoke (`tests.test_web_chat_renderer tests.test_web_chat tests.test_release_quality tests.test_orb_widget`) | **0** | 37 tests passed in 2.826 s (`QT_QPA_PLATFORM=offscreen`, `QTWEBENGINE_DISABLE_SANDBOX=1`). |
| `.\.venv-release\Scripts\python.exe -m mypy --config-file mypy.ini` | **0** | `Success: no issues found in 3 source files`. |
| `.\.venv-release\Scripts\python.exe -m flake8 --select=E9,F63,F7,F82 asher tests main.py` | **0** | 0 critical syntax/undefined-name errors. |
| Negative path: `main.py --release-smoke --live --report ... --runtime-dir ...` | **1** | Raised `ValueError: Release smoke requires --report, disposable --runtime-dir and dry run`. |
| Positive path: `main.py --release-smoke --report ... --runtime-dir ...` | **0** | Validated `{"passed": true, "dry_run": true, "outcomes": ["dry_run"]}`. |
| `scripts/profile_backup.py` CLI (`backup`, negative `restore` onto existing profile, `restore` onto new profile) | **0 / 1 / 0** | Backup succeeded; restore onto existing profile refused with `FileExistsError`; restore onto new profile succeeded. |
| Negative path: `scripts/benchmark_release.py voice --output ...` (without `--microphone`) | **1** | Failed closed cleanly (`"passed": false, "error_type": "ValueError"`). |
| Short soak smoke: `scripts/benchmark_release.py soak --seconds 2 --interval 1 --output ...` (`QT_QPA_PLATFORM=offscreen`) | **0** | 2 jobs, 19 heartbeats, `"passed": true`, honestly reported `"eight_hour_gate": "NOT RUN (short smoke only)"`. |
| **`scripts/build_windows_release.ps1 -SkipDependencyInstall -SkipInstaller`** | **1** | **FAILED** at `release_inventory.py` (`ValueError: Artifact contains a prohibited private/runtime file` on `_internal/faster_whisper/assets/silero_vad_v6.onnx`). No `release-manifest.json`, portable ZIP, or `SHA256SUMS.txt` was produced. |
| Direct frozen smoke on compiled `artifacts/release/ASHER/ASHER.exe --release-smoke` (`Start-Process -Wait`) | **0** | Frozen `ASHER.exe` itself booted and passed `--release-smoke` (`"passed": true`). |

### Platform / manual gates NOT RUN
- **NOT RUN:** Clean-machine Windows 11 install & upgrade/uninstall test using `ASHER-1.0.0rc13-Setup.exe` (`ISCC.exe` / Inno Setup 6 is not installed on this host).
- **NOT RUN:** GitHub Actions CI workflow (`.github/workflows/ci.yml`) remote run (`feature/p13-release-quality` has no P13 commit or remote push).
- **NOT RUN:** 8-hour continuous soak (`--seconds 28800`), live hardware WebGL/3-resolution UI inspection, and physical microphone + Ollama end-to-end latency profile (`benchmark_release.py voice --microphone`).

---

## Findings, ordered by severity

### Blocker B1 — Uncommitted P13 slice and missing `docs/roadmap/handoffs/P13.md`
- **Location:** `D:\VOICE AI-P13` working tree; missing `docs/roadmap/handoffs/P13.md`.
- **Observed evidence:** `git rev-parse HEAD` is still P12 (`bba69ce`). All 16 P13 files (8 modified, 8 untracked) are uncommitted, no P13 remote branch exists, and `Test-Path docs/roadmap/handoffs/P13.md` is `False`. Note also `scripts/release_inventory.py:21` records `source_dirty: true` when uncommitted work is present.
- **Expected behavior:** A committed P13 branch with an accurate `docs/roadmap/handoffs/P13.md` containing the release-gate checklist and real measured outputs.
- **Minimal fix:** Resolve B2/H1/M1 below, write `docs/roadmap/handoffs/P13.md`, and commit the scoped P13 changes on `feature/p13-release-quality`.

### Blocker B2 — `scripts/build_windows_release.ps1` fails its own `release_inventory.py` gate on `silero_vad_v6.onnx`
- **Location:** `asher/release.py:36-40` (`artifact_manifest`), `scripts/build_windows_release.ps1:64,94-95`.
- **Concrete reproduction:** Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_release.ps1 -SkipDependencyInstall -SkipInstaller` in `D:\VOICE AI-P13`.
  1. Line 64 instructs PyInstaller to run `--collect-all faster_whisper`, which legitimately bundles `_internal/faster_whisper/assets/silero_vad_v6.onnx`.
  2. Line 94 runs `scripts/release_inventory.py` -> `asher.release.artifact_manifest()`.
  3. `asher/release.py:36-39` only exempts `/openwakeword/resources/` from the `.onnx` prohibition (`public_wake_model = '/openwakeword/resources/' in '/' + relative.lower()`).
  4. `artifact_manifest` raises `ValueError: Artifact contains a prohibited private/runtime file`, causing `build_windows_release.ps1` to throw and exit 1 before creating `release-manifest.json`, `ASHER-1.0.0rc13-windows-x64.zip`, or `SHA256SUMS.txt`. `.github/workflows/ci.yml:59` executes this same step and will fail identically.
- **Expected behavior:** Legitimate bundled third-party package assets explicitly collected by the build (`_internal/faster_whisper/assets/` and `_internal/openwakeword/resources/`) pass `artifact_manifest`, while private/unbundled `.onnx` models outside those directories remain blocked.
- **Minimal fix:** Update `asher/release.py:36` to allow `/faster_whisper/assets/` alongside `/openwakeword/resources/` (and add a regression test in `tests/test_release_candidate.py` verifying `faster_whisper/assets/silero_vad_v6.onnx` passes while `models/owner.onnx` still fails). Re-run `build_windows_release.ps1` and `scripts/verify_release.py` to completion.

### High H1 — Missing user-facing setup, upgrade/rollback, and signed/unsigned disclosure docs
- **Location:** `ASHER_PRD.md:515-517`, `README.md:11-15`.
- **Observed evidence:** `ASHER_PRD.md` requires *"write user-facing setup/recovery docs. Pass: release gate checklist with real outputs, signed/unsigned status clearly disclosed, no invented metrics, stable versioned release candidate."*
  - Zero documentation files were created or updated in P13.
  - `README.md:11-13` still instructs users to run legacy unversioned `ASHER-Setup.exe` / `ASHER-windows-x64.zip`, whereas `scripts/installer.iss:21` and `scripts/build_windows_release.ps1:31` produce `ASHER-1.0.0rc13-Setup.exe` and `ASHER-1.0.0rc13-windows-x64.zip`.
  - No user-facing instructions exist for `scripts/profile_backup.py` (`backup` / `restore` rollback workflow), `SHA256SUMS.txt` verification, or disclosure that release executables and installers are currently **unsigned** (`scripts/installer.iss` defines no `SignTool`).
- **Expected behavior:** Clear user-facing setup, upgrade, backup/rollback, checksum verification, and unsigned-binary disclosure documentation matching actual versioned outputs.
- **Minimal fix:** Update `README.md` (or add a linked `docs/RELEASE_AND_RECOVERY.md`) documenting versioned filenames, `profile_backup.py` backup/rollback steps, checksum verification, and explicit unsigned-artifact disclosure.

### High H2 — Required P13 live/hardware release gates remain unexecuted
- **Location:** `ASHER_PRD.md:517`, `docs/benchmarks/`.
- **Observed evidence:** Only a 2-second offscreen soak was executed. No P13 soak or voice benchmark artifact was generated/recorded (`docs/benchmarks/` contains only `local_phase5.json` and `p09_local_comparison.json`). Live Inno Setup installation/upgrade/uninstall, live hardware UI/WebGL check, 8-hour soak, and live microphone/Ollama latency profile are all NOT RUN.
- **Expected behavior:** Real measured outputs recorded for supported checks, with any skipped Windows hardware/soak/installer gates explicitly marked NOT RUN in the release checklist.
- **Minimal fix:** Execute `scripts/build_windows_release.ps1` + `scripts/verify_release.py`, record a bounded soak/smoke artifact and CI workflow status, and explicitly document all unrun owner/hardware gates (8-hour soak, Inno Setup installer, live mic/GPU latency) in `docs/roadmap/handoffs/P13.md`.

### Medium M1 — Optional Inno Setup installer excluded from `SHA256SUMS.txt`
- **Location:** `scripts/build_windows_release.ps1:99-113`.
- **Concrete reproduction:** When `ISCC.exe` is installed and `-SkipInstaller` is omitted, line 102 writes `ASHER-<version>-Setup.exe` to `$ReleaseRoot`, but line 110 hardcodes checksum generation only over `@($ZipOutput, (Join-Path $ReleaseRoot 'release-manifest.json'))`.
- **Expected behavior:** When `ASHER-<version>-Setup.exe` is compiled, its SHA-256 hash should also be written to `SHA256SUMS.txt`.
- **Minimal fix:** Append the compiled installer path to the checksum target array whenever it exists under `$ReleaseRoot`.

### Medium M2 — Risk: `--release-smoke` gated on interactive desktop monitor (`main.py:127-130`) + hardcoded report field (`asher/release.py:58`)
- **Location:** `main.py:126-133`, `asher/release.py:58`.
- **Observation (speculative CI risk + minor truthfulness gap):** `main.py:127-130` requires `WindowsSessionMonitor.registered` and `not controller.desktop_blocked` (`OpenInputDesktop` -> `'Default'`) before running `if args.release_smoke:`. On this local interactive desktop, `ASHER.exe --release-smoke` returned 0; however, on non-interactive Windows CI runners where no `'Default'` input desktop is attached, `scripts/verify_release.py` may fail with exit code 2. Additionally, `asher/release.py:58` hardcodes `'session_monitor': True` instead of reading `bool(controller._desktop_monitor and controller._desktop_monitor.registered)`.
- **Minimal fix:** Read `'session_monitor'` from actual monitor state in `asher/release.py:58`, and verify `.github/workflows/ci.yml` on GitHub Actions `windows-latest` once pushed.

### Low L1 — `requirements-release.lock` includes CI/test packages (`pytest`, `mypy`, `flake8`) in bundle environment
- **Location:** `requirements-release.lock:18,35,72`, `.github/workflows/ci.yml:41`.
- **Observation:** Installing test/lint tooling into the packaging environment caused PyInstaller to run `hook-pytest.py` (`build` log) while analyzing imports. Excluding `pytest`, `mypy`, and `flake8` via PyInstaller `--exclude-module` (or separating CI-only tools from the app freeze) keeps the public bundle lean.

---

## Narrow prompt for the original implementer

> P13 review **FAIL** in `D:\VOICE AI-P13` (`feature/p13-release-quality`, HEAD `bba69ce`):
> 1. **Fix `artifact_manifest` blocker (`asher/release.py:36`)**: `scripts/build_windows_release.ps1` failed at `release_inventory.py` because PyInstaller's `--collect-all faster_whisper` bundles `_internal/faster_whisper/assets/silero_vad_v6.onnx`, which was rejected by the `.onnx` allowlist. Allow `/faster_whisper/assets/` alongside `/openwakeword/resources/`, add a test in `tests/test_release_candidate.py` confirming `silero_vad_v6.onnx` passes while unapproved `.onnx` files still fail, then re-run `.\scripts\build_windows_release.ps1 -SkipDependencyInstall -SkipInstaller` and `.\.venv\Scripts\python.exe -B scripts/verify_release.py artifacts/release/ASHER --manifest artifacts/release/release-manifest.json --output artifacts/release/smoke-report.json`.
> 2. **Include Setup EXE in `SHA256SUMS.txt` (`scripts/build_windows_release.ps1:110`)** when compiled, and derive `'session_monitor'` in `asher/release.py:58` from actual monitor state rather than hardcoding `True`.
> 3. **Add required P13 user-facing docs (`README.md` / `docs/RELEASE_AND_RECOVERY.md`)**: align filenames (`ASHER-1.0.0rc13-Setup.exe`, `ASHER-1.0.0rc13-windows-x64.zip`), document `scripts/profile_backup.py` backup/restore rollback and `SHA256SUMS.txt` verification, and explicitly disclose that binaries/installers are unsigned.
> 4. **Commit & write `docs/roadmap/handoffs/P13.md`**: commit the clean P13 slice on `feature/p13-release-quality`, record exact commands/outputs (including build + `verify_release.py` + `run_tests.ps1`), and honestly list unrun hardware/manual gates (8-hour soak, Inno Setup `ISCC.exe` install, live mic/GPU latency, remote CI push). Request independent re-review after commit.
