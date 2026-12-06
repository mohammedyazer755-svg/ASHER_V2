# Restore ASHER from GitHub

Recovery recipe recorded on 2026-12-06 for Windows x64 and CPython 3.12.3.
The source repository is https://github.com/mohammedyazer755-svg/ASHER_V2.

## Requirements

- Windows 11, Git and Python 3.12 (3.12.3 was used for this snapshot).
- `requirements.txt` includes pinned core and optional desktop/voice dependencies.
- `requirements-restore.lock` captures all 91 distributions installed in the working `.venv`, including transitive dependencies, personal speech and development tools. That environment passed `pip check` when captured. This file is the preferred package recipe for restoring this checkout.
- `requirements-personal.txt` describes the optional neural speech profile. Those packages are already in the restore snapshot.
- `requirements-release.lock` is the older isolated P13 packaging environment. Keep using it for release builds; it is a different snapshot.
- Ollama, local model weights, browser binaries, NVIDIA drivers, Android tooling and personal data are separate from pip packages.

## Fresh checkout

```powershell
git clone https://github.com/mohammedyazer755-svg/ASHER_V2.git "VOICE AI"
Set-Location -LiteralPath '.\VOICE AI'
py -3.12 -m venv .venv
.\install.ps1 -RestoreSnapshot
.\.venv\Scripts\python.exe -m pip check
```

Use the branch containing this guide if it has not been merged into `main`.
For manual installation, run `.\.venv\Scripts\python.exe -m pip install -r requirements-restore.lock` instead of the installer, and copy `.env.example` to `.env` only if no private configuration has been restored. Install into a fresh environment to avoid retaining unrelated packages.

Restore the private `.env` from your backup to keep the same settings. The template has defaults and empty key fields; it cannot recover provider credentials. Reconfigure Windows Credential Manager entries on a new machine. Do not upload these to GitHub.

If using browser automation, download its browser separately:

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
```

Install Ollama separately and pull the exact model selected by your private `ASHER_OLLAMA_MODEL`. The installer checks `qwen3.5:9b`, whereas `.env.example` currently selects `qwen3:4b`; preserve your configured value. Whisper/Hugging Face weights download separately on use, or can be restored from a private cache backup. Kokoro voice/model assets and custom WakeNet/VoiceGuard files also need their own backup. Torch, torchaudio and SpeechBrain were absent from this `.venv`; the snapshot does not recreate a training environment.

Optional Android companion builds use the instructions in `android/README.md`, including its own Gradle/JDK/SDK requirements.

## Preserve before deletion

GitHub does not contain ignored files. Preserve these privately outside the project folder:

- `.env` and any still-needed environment backup; customized `apps.json`.
- `asher.db`, SQLite sidecars and databases under `data/`; project-local `.asher/` if present.
- `models/`, `recordings/`, `evaluations/`, any wanted logs/screenshots and audit exports.
- The active external runtime: `ASHER_RUNTIME_DIR` if configured; otherwise `%APPDATA%\ASHER`, or the existing legacy `%LOCALAPPDATA%\Asher` profile. See [profile backup](docs/RELEASE_AND_RECOVERY.md#preserve-a-profile-before-upgrade) for a SQLite-safe backup. Stop ASHER before copying runtime files; do not copy a live database as a loose file.
- The checkout's `.git/asher-recovery/` contains archived worktrees and private recovery material. A clone does not reproduce its uncommitted or ignored files. Keep a private copy of that directory if those archives matter, and a `git bundle create <outside-project-path> --all` for committed local refs.

Ollama/Hugging Face caches outside the checkout survive deleting this project folder, but will need separate handling when moving machines or clearing caches. Package requirements cannot reconstruct recordings, learned models, memory or credentials.

## Verify the restored copy

```powershell
.\.venv\Scripts\python.exe -m pip check
.\run_tests.ps1
.\run_asher.ps1 -Mode headless
```

After checking private settings and restored data, launch the UI using `.\run_asher.ps1 -Mode ui`. Check microphone, selected model, speech output and any personal model paths on the target computer. Passing package checks does not verify hardware or speech accuracy. Identical package versions alone do not guarantee identical inference or byte-identical builds; retain weights and their hashes when exact model recovery matters.
