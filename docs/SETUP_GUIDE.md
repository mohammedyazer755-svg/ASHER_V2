# ASHER Windows setup and release guide

ASHER targets Windows 11 x64. The desktop uses PySide6, Ollama supplies the local language model, and Faster-Whisper supplies local speech recognition.

## Install the desktop build

1. Install [Ollama for Windows](https://ollama.com/download/windows), launch it, and run `ollama pull qwen3.5:9b` in PowerShell.
2. Run `ASHER-Setup.exe` from a trusted ASHER release. The per-user installer places the application in `%LOCALAPPDATA%\Programs\ASHER` and adds an ASHER shortcut to the Start Menu. It does not require administrator access.
3. Start ASHER, open **Settings → Voice → Audio and model setup wizard**, select a named input device, test the microphone and speakers, and run the model readiness check.
4. Say **“Hey Asher, open Calculator”** when the wizard starts listening. The command still goes through ASHER's normal policy and action verification.

The portable alternative is `ASHER-windows-x64.zip`: extract the archive and run `ASHER.exe`. Ollama and the model are not bundled. Faster-Whisper weights download on first initialization; connect to the internet once or pre-cache the selected weights before offline use.

Fresh user state is created under `%APPDATA%\ASHER`. Upgrades that find an older non-empty `%LOCALAPPDATA%\Asher` profile continue using it, which preserves existing memory and application settings. Uninstall removes the program directory and shortcuts. User data is deliberately retained; remove `%APPDATA%\ASHER` yourself only when you intend to erase memory, settings, and local audit data.

## Build a Windows package from source

Use Windows 11 and Python 3.12 or newer. First install the source runtime and its model prerequisites as described in [the README](../README.md#install), then build:

```powershell
.\install.ps1
.\scripts\build_windows_release.ps1
```

The builder uses PyInstaller 6.22.3 to create a one-folder app that contains the Python runtime, PySide6 and QtWebEngine, Faster-Whisper/CTranslate2, sound input support, and ASHER's local web, orb, companion, and icon assets. It writes:

- `artifacts\release\ASHER\` — unpacked portable application.
- `artifacts\release\ASHER-windows-x64.zip` — portable archive.
- `artifacts\release\ASHER-Setup.exe` — optional Inno Setup installer, when `ISCC.exe` is available.

Use `-SkipInstaller` for a ZIP-only build. `-SkipDependencyInstall` is intended for CI after the pinned builder tool is already installed. The installer is per-user and has no service, autorun, or custom registry hooks. Inno Setup creates its standard uninstall entry and removes it as part of uninstall.

## Continuous integration

`.github/workflows/ci.yml` runs on GitHub's Windows runner with Python 3.12. It creates the project `.venv`, installs the pinned application requirements and CI tools, runs the configured mypy and flake8 checks, invokes `run_tests.ps1`, exercises Qt/WebEngine under the offscreen platform, and builds/uploads a portable Windows artifact.

Run the same primary local checks with:

```powershell
$env:ASHER_DRY_RUN = 'true'
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
.\.venv\Scripts\python.exe -m mypy --config-file mypy.ini
.\.venv\Scripts\python.exe -m flake8 --select=E9,F63,F7,F82 asher tests main.py
```

`tests/test_distribution.py` simulates a fresh roaming profile, retained LocalAppData upgrades, memory/settings persistence after database re-open, and removal of program files without touching user data, registry state, or running processes.

## Hardware guidance and measured performance

ASHER recommends Windows 11, 16 GB RAM, an NVIDIA RTX card with 6 GB or more VRAM for local LLM use, and an SSD with about 20 GB free for Python dependencies and model weights. The measured machine was stronger than the minimum: Windows 11 build 26200, Python 3.12.3, about 24 GB RAM, and an RTX 4060 Laptop GPU with 8 GB VRAM.

| Stage | Recorded measurement |
| --- | --- |
| Faster-Whisper model initialization | 4.12 s |
| Faster-Whisper warm transcription of a 5.14 s synthetic clip | 302.4 ms median (3 runs) |
| Ollama first request, including model load | 9.62 s wall time; 7.24 s model load |
| Ollama warm generation | 42.19 tokens/s median (3 runs) |
| Ollama warm request | 2.16 s median for 86 generated tokens |

These are provider microbenchmarks, not measured microphone-to-action latency. Full hardware and model details are in [`local_phase5.json`](benchmarks/local_phase5.json). Compare devices using the same model, audio fixture, warmup, and decode settings. A CPU fallback is supported, but CPU latency has not been measured for this release. A 6 GB GPU may need partial CPU offload or a smaller Ollama model.

## Troubleshooting

- **Ollama is disconnected:** start Ollama, check `ollama list`, and confirm `qwen3.5:9b` is installed.
- **Microphone is silent or wrong:** open the setup wizard, select the device by its Windows name, run the live meter test, then apply the selection in Settings.
- **No speaker output:** run the speaker chime test and check the Windows default output device and volume.
- **Speech model is not ready:** check Settings → Diagnostics, CUDA driver/runtime availability, and free disk/RAM. CPU int8 remains a fallback.
- **Protected action is denied:** verify the owner session. Device-authentication requirements remain in effect after installation.
- **Uninstall:** use Windows Installed Apps or the Start Menu uninstaller. The app folder and shortcuts are removed; `%APPDATA%\ASHER` is kept so a reinstall can restore the profile.
