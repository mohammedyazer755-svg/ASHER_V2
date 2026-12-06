# ASHER

**Restoring after deleting a checkout:** follow [RESTORE.md](RESTORE.md). The full installed Python environment is captured in `requirements-restore.lock`; private profiles, credentials and model weights require separate backup.

**Working Windows checkout:** `D:\VOICE AI`. Double-click **`START_ASHER.cmd`** for the live cinematic assistant with automatic microphone listening. See [START_HERE.md](START_HERE.md) for controls and [ONLINE_SETUP.md](ONLINE_SETUP.md) for Gemini or Groq key setup. Archived phase worktrees are private recovery copies under `.git/asher-recovery/`.

ASHER is a private, local-first Windows 11 voice assistant for conversation, desktop actions, and user-controlled memory.

The source checkout also includes a [personal companion guide](docs/PERSONAL_COMPANION.md): editable profiles, opt-in local experience review, semantic recall, approved routines/reminders, optional local female neural speech and selected-window assistance. Model training remains disabled; future dataset/evaluation tooling does not activate or train a model.

Current English/Tamil voice work and its failed microphone acceptance are recorded in the [voice-first results](docs/qa/VOICE_FIRST_ACCEPTANCE.md). Automated contract passes do not establish reliable physical speech recognition.

Speech recognition uses Faster-Whisper, reasoning uses Ollama, and the desktop uses PySide6 with a local web chat surface. The companion follows assistant state and pauses when hidden or minimized. **Settings → Appearance → Low-Resource / Minimal Mode** selects a lightweight 2D Qt orb.

## Install

### Windows desktop package

The P13 candidate filenames are `ASHER-1.0.0rc13-Setup.exe` (when built with Inno Setup) and `ASHER-1.0.0rc13-windows-x64.zip`. The per-user installer places the app under `%LOCALAPPDATA%\Programs\ASHER` and adds shortcuts without administrator access. For a portable copy, extract the ZIP and run `ASHER.exe`. Ollama/Qwen and Whisper weights are separate requirements for model-backed conversation and speech; deterministic text commands remain available when those optional models are absent.

Build with `scripts\build_windows_release.ps1` using the captured Windows/Python 3.12.3 package versions in `requirements-release.lock`. Outputs under `artifacts\release` include the versioned ZIP, `release-manifest.json` and `SHA256SUMS.txt`; Inno Setup additionally produces the versioned Setup EXE when `ISCC.exe` is installed. CI verifies the frozen executable before uploading the selected public artifacts.

**The candidate binaries and installers are unsigned.** Verify hashes before use; hashes detect changes but do not authenticate the publisher. This candidate still has manual release gates. See [release, backup and recovery instructions](docs/RELEASE_AND_RECOVERY.md) and the [P13 handoff on GitHub](https://github.com/mohammedyazer755-svg/ASHER_V2/blob/feature/p13-release-quality/docs/roadmap/handoffs/P13.md) for executed checks and remaining limits.

ASHER stores a new profile in `%APPDATA%\ASHER`. An existing profile in `%LOCALAPPDATA%\Asher` stays at its current location during upgrades, so existing memory and preferences remain available. Uninstall removes the application files and shortcuts while preserving the user profile; use the Memory page or delete the profile folder yourself if you want to remove private data.

The source-checkout path below is intended for contributors and users who want to edit the project:

Install [Python 3.12+](https://www.python.org/downloads/windows/) and [Ollama for Windows](https://ollama.com/download/windows), start Ollama, then open PowerShell in the project folder:

```powershell
ollama pull qwen3.5:9b
.\install.ps1
.\run_tests.ps1
.\run_asher.ps1 -Mode ui
```

The source installer checks Windows 11, Python, RAM, NVIDIA hardware/driver availability, the local Ollama service, and the exact model tag. Missing Ollama/models produce a visible warning and permit deterministic text fallback. It creates `.venv` if needed, installs the exact top-level package versions in `requirements.txt` and its included files, checks dependency consistency, and probes CTranslate2 CUDA device availability. Existing `.env` files are preserved. Models download only through an explicit request or speech-model use; pre-cache weights before offline speech use.

```powershell
.\install.ps1 -CheckOnly          # Read-only prerequisite check
.\install.ps1 -PullModel          # Download the required model if missing
.\install.ps1 -PythonExe 'C:\Python312\python.exe'
```

Whisper weights download separately on first use; pre-cache the selected model before offline use. A detected GPU does not prove that the complete workload fits in VRAM. Optional VoiceGuard training additionally requires a compatible Torch/torchaudio pair and SpeechBrain; existing enrollment and readiness checks apply. Missing verification never silently authenticates a speaker as the owner.

## Hardware recommendations

| Component | Recommendation |
| --- | --- |
| Operating system | Windows 11, client build 22000 or newer |
| Python | 3.12+; the measured release environment uses 3.12.3 |
| Memory | **16 GB RAM** minimum recommendation; 24–32 GB gives concurrent models more room |
| GPU | **NVIDIA RTX with 6 GB+ VRAM** as an entry tier; prefer 8–12 GB or more for the default 9B model and speech recognition |
| CPU fallback | Modern multicore x64 CPU, Whisper `int8`, and Ollama CPU inference; expect longer latency |
| Storage | SSD with about 20 GB free for the environment and weights; additional recordings/models need more space |
| Audio | Microphone and speakers or headphones |

The [official Ollama listing](https://ollama.com/library/qwen3.5) reports about **6.6 GB** for `qwen3.5:9b`. Download size is not total runtime VRAM: a 6 GB card cannot hold all those weights plus context and speech buffers. Partial CPU offload or a smaller configured model may be necessary. [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper#gpu) documents CUDA 12/cuDNN 9 support and CPU operation.

## Launch modes

```powershell
.\run_asher.ps1 -Mode ui                    # Desktop, dry run
.\run_asher.ps1 -Mode headless              # Interactive terminal, dry run
.\run_asher.ps1 -Mode ui -Live              # Enable supported real actions
.\run_asher.ps1 -Mode voice -Live           # Explicit microphone runtime
.\run_asher.ps1 -Mode headless -RuntimeDir 'D:\AsherRuntime'
```

`headless` maps to `main.py --text`: no GUI or microphone starts. `text` remains a compatible alias; type `exit` to leave. Without `-Live`, the launcher forces dry-run mode even if a previous shell set `ASHER_DRY_RUN=false`. Dry runs do not launch apps, change volume, or navigate browsers; approved local memory changes still write to the selected runtime database.

`logs/launcher-YYYYMMDD.log` contains lifecycle timestamps, mode, live/dry-run selection, and exit codes. Conversation, audio, and credentials are not copied into this log. The launcher restores the caller's working directory and dry-run variable.

## Five flagship workflows

Use these exact commands in voice mode. Omit “Hey Asher” in text/chat mode. Speech permissions still depend on the authenticated speaker/session.

| Workflow | Sample voice command | Observable result |
| --- | --- | --- |
| App launch | **“Hey Asher, open calculator”** | A matching application window must appear before success is reported; verified tool cards include the process ID |
| Volume and system control | **“Hey Asher, volume up”**, **“Hey Asher, volume down”**, **“Hey Asher, mute”**, **“Hey Asher, what time is it”** | Windows Core Audio reads endpoint state before and after changes and reports the observed volume or mute state |
| Web search | **“Hey Asher, search Google for binary search in Python”** | An encoded search URL and observed browser window after dispatch |
| Reasoning and code | **“Hey Asher, explain why binary search is faster and show Python code”** | A conversational Ollama answer, formatted fenced code, and escaped user/model HTML |
| Local memory | **“Hey Asher, remember that project language is Python”**, then **“Hey Asher, recall project language”** | Approve the exact write, including required device authentication, then retrieve the stored value |

The Settings audio wizard lists readable microphone names, displays a live input meter, plays a speaker test chime, checks Ollama and Faster-Whisper readiness, and guides a first spoken command. Core Audio outcomes are verified by reading the Windows endpoint before and after changes. Browser-window evidence confirms dispatch, not search-result quality. Generated code is displayed and is not automatically executed.

### Cancellation and memory

**Stop** or **Esc** cancels the current request, interrupts owned subprocesses/providers, stops playback, and records “Cancelled by user.” Late results cannot become the next turn's reply. In a memory editor, Esc first discards the edit. **Emergency stop** or **Ctrl+Shift+Space** also latches the stop barrier; reset it explicitly before further actions. Cancellation cannot undo completed actions.

The Memory page supports authorized key/value inspection, search, inline value editing, per-record deletion, wipe, and JSON export. Sensitive values remain masked until revealed. Changes and export use existing controller permission/device-authentication checks. Export creates a local JSON file containing private content; choose its destination accordingly.

## Local processing and security

The header shows **🟢 100% Local Processing (Whisper + Ollama)** when no cloud processing provider is configured, or **🟡 Cloud Provider Configured** when one is configured, even if cloud use is disabled. The badge describes processing providers; explicitly requested searches and external communication can still use the network.

- Typed tools enforce argument schemas, role/session policy, and risk-based confirmations.
- Consequential previews show arguments, target paths, and risk classifications; credentials are redacted.
- Memory and audit data remain in the local runtime. SQLite is **not encrypted by ASHER**; use Windows account protections and disk encryption where needed.
- Memory rejects credential-like values. A confirmation click alone is not device-authentication proof.
- Optional cloud providers are controlled separately from explicitly requested web navigation.

## Verification

Reproduce the result instead of relying on a fixed test-count badge:

```powershell
.\run_tests.ps1
```

This runs syntax checks, the complete unittest suite, and the deterministic legacy voice smoke test. `-Fast` skips only the additional legacy smoke test. The direct release gate is:

```powershell
$env:ASHER_DRY_RUN = 'true'
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
```

Run flagship integration tests alone:

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_flagship_workflows -v
```

The GitHub Actions workflow runs on Windows with Python 3.12. It performs mypy checks on configuration, runtime paths, and SQLite lifecycle code; runs flake8's fatal syntax and undefined-name checks across the source and tests; executes `run_tests.ps1`; runs Qt/WebEngine offscreen smoke tests; and builds the portable release artifact.

Distribution lifecycle tests can be run independently:

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests/test_distribution.py
```

They exercise wake-phrase parsing, the desktop adapter, planner/provider validation, policy, real tool handlers, audit/request tracing, formatting, persistent memory, and mid-execution cancellation. OS launch/media/browser boundaries, speech output, device authentication, and LLM transport are fixtures. They do not measure live speech accuracy or hardware throughput. Offscreen UI checks do not replace screen-reader and hardware WebGL testing.

## Measured performance

[Recorded evidence](docs/benchmarks/local_phase5.json), measured **2026-09-27 UTC** on Windows 11 build 26200, Python 3.12.3, about 24 GB RAM, and an **RTX 4060 Laptop GPU with 8 GB VRAM**, driver 610.62.

- Faster-Whisper 1.2.1 / CTranslate2 4.8.1: `distil-large-v3`, CUDA `int8_float16`, beam size 5.
- Ollama 0.34.0: `qwen3.5:9b`, 8,192-token context limit, thinking disabled, generation capped at 128 tokens.

| Measurement | Observed result |
| --- | --- |
| Whisper warm transcription of a 5.14-second synthetic clip | **302.4 ms median**; three samples: 296.1, 305.9, 302.4 ms |
| Whisper initial load | **4.12 s**; warmup decode: 810.1 ms |
| Ollama warm generation | **42.19 tokens/sec median**; three samples: 42.191, 41.865, 42.372 |
| Ollama warm request wall time | **2.16 s median**, 86 generated tokens per request |
| Ollama first observed request | **9.62 s wall time**, including 7.24 s reported model loading |

These are sequential **provider microbenchmarks**, not microphone-to-reply latency or accuracy scores. The clip uses the public phrase in the report, synthesized by Microsoft David. Capture, wake detection, authentication, planning, tools, TTS, concurrent model residency, and GUI work add overhead. There is no general sub-second or zero-latency promise. CPU performance has not been measured for this release.

Tokens/sec is `eval_count / (eval_duration_ns / 1e9)`, using Ollama's [documented counters](https://docs.ollama.com/api/chat). Whisper timing includes complete segment decoding through ASHER's transcriber after separate load/warmup.

Reproduce with cached Whisper weights and local Ollama:

```powershell
.\.venv\Scripts\python.exe -B benchmark_flagship.py --synthetic --output logs/benchmark.json
.\.venv\Scripts\python.exe -B benchmark_flagship.py --audio 'D:\Audio\sample.wav' --device cpu --output logs/benchmark-cpu.json
```

The benchmark uses loopback Ollama only, bypasses HTTP proxies, does not download missing Whisper weights, and exits nonzero if either provider cannot be measured. Reports include hardware/configuration, timings, token counters, and an audio hash; user transcripts and input paths are omitted. Compare the same fixture/model/device/context/warmup conditions before interpreting changes.

## Project map

| Location | Responsibility |
| --- | --- |
| `asher/agent/` | Request planning/execution lifecycle |
| `asher/security/`, `asher/tools/` | Policy, confirmations, typed tools, and evidence |
| `asher/voice/` | Capture, wake detection, Whisper, speaker verification, and TTS |
| `asher/memory/` | Local persistence and retrieval |
| `asher/ui/views/`, `asher/ui/theme_tokens.py` | Modular Qt pages and shared design tokens |
| `asher/ui/web_chat/`, `asher/ui/web_orb/` | Local web surfaces and companion rendering |
| `tests/` | Integration, security, voice, and UI regressions |
| `android/` | Optional [Android companion protocol](android/README.md) |

## Troubleshooting

- **Missing Ollama/model:** start Ollama, run `ollama list`, then `ollama pull qwen3.5:9b` if needed.
- **CPU speech fallback:** check Settings → Diagnostics, NVIDIA drivers, and local CUDA runtime packages; keep CPU int8 available if GPU decoding fails.
- **Slow first turn:** distinguish model loading from warm inference; check RAM/VRAM and use Minimal Mode to reduce rendering work.
- **Protected action denied:** review the owner session and Windows Hello readiness. A confirmation click alone is not device proof.
- **Dependency installation fails:** use Python 3.12 and a fresh checkout/environment, preserving existing custom GPU packages.
- **VoiceGuard missing:** use enrollment/readiness checks and install separate ML dependencies. An absent model is not verified identity.
