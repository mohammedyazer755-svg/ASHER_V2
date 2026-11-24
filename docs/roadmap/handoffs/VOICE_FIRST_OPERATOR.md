# Voice-first operator: implementation and verification handoff

2026-11-24, Asia/Calcutta. Existing checkout `D:\VOICE AI`; branch `feature/p15-personal-operator`; baseline HEAD `69493a2a79c79e977b1719acbd47779583dfcb8c`. These are uncommitted working-tree changes. No push, merge, reset, deletion of worktrees or unrelated cleanup was performed.

The starting tree already contained substantial continuity/personal-service work and unrelated UI styling. Those changes and owner data were preserved; the full diff against HEAD is not solely this slice. Root PRD, current controller/voice/memory/supervisor contracts and tests were inspected. No new orchestration or permission engine was introduced. See [architecture/scope](../VOICE_FIRST_OPERATOR.md) and [acceptance](../../qa/VOICE_FIRST_ACCEPTANCE.md).

## Implemented and bounded

- Desktop status/continue follows the original live request context so an existing task approval is not accidentally cancelled. Cross-session adoption is denied; a new goal supersedes old approval.
- Local English/Tamil preferences, narrow command aliases/wake normalization, five-minute idle setting, finality/language checks, bounded quiet-input gain and lock checks including streaming wake. No confidence/authentication threshold reductions.
- Bilingual female TTS reuses English Kokoro; a separately owned, offline Tamil worker supplies a clearly labelled basic robotic fallback. The optional neural Tamil installer is prepared but unexecuted. It uses a separate inference venv, hidden local token entry and pinned asset revisions, not model training.
- Bounded earlier user statements stay in local working context. Explicit task-note saving uses existing MemoryStore approval/readback; restoring after restart restores notes only, never effects/authority.
- Trusted local project profiles support explicit `delegate to profile ID: GOAL` through the existing supervisor/native approval. Missing/invalid profiles fail closed. Private profile IDs are excluded from model-visible tool schemas. No actual owner profile/live delegation was configured.
- Application contract deck extended to 100 distinct scenarios, including guest/expired authority, waiting confirmation, Tamil/mixed aliases and denial cases. Same words under different authority are deliberately separate scenarios.

## Paths modified by this slice

Existing integration files: `asher/agent/{controller,project_supervisor}.py`, `asher/brain/{deterministic,goals,providers,routing}.py`, `asher/config.py`, `asher/memory/working.py`, `asher/personal/service.py`, `asher/tools/files.py`, `asher/ui/companion_adapter.py`, `asher/voice/{runtime,transcription,pipeline,tts,wakeword,neural_tts}.py`, `.gitignore`, `README.md`, `docs/PERSONAL_COMPANION.md`. Several already contained earlier changes.

New files: `asher/agent/project_profiles.py`, `asher/voice/{languages,audio_preparation,bilingual_tts,tamil_worker}.py`, `scripts/{check_voice_acceptance,setup_tamil_voice}.py`, `tests/{test_bilingual_companion,test_operator_release_contracts}.py`, and the three voice-first documents. Extended existing untracked `scripts/{setup_personal_models,benchmark_personal_reliability}.py` and `tests/test_reliability_upgrade.py`. Earlier orb fixes remain in `web_orb/{motion,orb}.js`, `web_orb/ultron_exact/orbScene.js` and `web_orb_widget.py`; they were not redesigned in this verification.

Private `.env` changed only speech settings: `en,ta`, idle 300 seconds, installed multilingual-small ASR path and `asher_female_bilingual`. Existing API keys/provider settings were preserved and not printed. The configured reasoner remains Qwen2.5:3b; installed Qwen3:4b was not promoted. Logs, weights, `.env` and `project-profiles.json` are ignored. Existing local DB APIs/schema 9 were reused; no new migration or memory purge.

## Environment

Windows 11 build 26300; Python 3.12.3; Qt 6.11.2; i7-13650HX; approximately 23.7 GiB RAM; RTX 4060 Laptop 8 GiB, driver 610.62. Existing FasterWhisper 1.2.1, Kokoro/ONNX/eSpeak app dependencies reused. Public multilingual-small and Turbo inference weights and Qwen3:4b were downloaded into the existing runtime/Ollama cache. App dependencies were not upgraded wholesale; Torch/Parler inference environment was not installed. No training or cloud request was made by these voice tests.

## Exact commands and observed results

Unless noted, `python` below means `.\.venv\Scripts\python.exe -B`. Public fixture tests and owner microphone tests are distinct. Ignored evidence is under `logs/voice-first/`; earlier orb evidence is `logs/reliability-upgrade/orb-resize-verified.json`.

| Command | Observed result |
|---|---|
| `git status --short`; `git branch --show-current`; `git rev-parse HEAD` | Existing dirty tree and baseline above; unrelated work preserved. |
| `python -m unittest tests.test_operator_release_contracts tests.test_project_supervisor tests.test_coding_adapters` | Exit 0; 56 tests, 40.985 s. |
| First continuity/bilingual subset | Exit 1; 64 tests, one test incorrectly treated the guest/expired versions of three phrases as duplicate scenarios. The test now compares complete scenario contracts rather than words alone; no denied case removed. |
| `python -m unittest tests.test_bilingual_companion tests.test_reliability_upgrade tests.test_conversation_continuity tests.test_personal_companion tests.test_operator_release_contracts tests.test_voice_reliability tests.test_voice_transcription` | Exit 0; 100 tests, 55.071 s. Includes lock-before-inference, privacy, saved-note restart/no-replay and approval continuity fixtures. |
| Initial `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` (`full-windows.*`) | **Exit 1; 906 tests, 417.054 s, 22 errors.** All shared one new cancellation assumption: lightweight voice controllers need not expose `loop`. Optional-loop access restored; existing waiting-task protection remains. This was an introduced compatibility regression, not 22 unrelated defects. |
| Corrected full runner (`full-windows-verified.*`) | **Exit 0; 907 tests, 216.219 s, OK**, syntax/import and legacy offline voice smoke passed. This run started before the final generic-Tamil-error guard/test; the final full run below includes that change. |
| First affected-test command (`voice-regression-fix.*`) | Exit 1; 59 tests, 14.155 s: the command incorrectly named nonexistent `tests.test_voice_meter`. Actual loaded tests passed. The corrected command below uses discovered module names. |
| `python -m unittest tests.test_bilingual_companion tests.test_wake_word_runtime_binding tests.test_voice_wake_capture tests.test_voice_reliability tests.test_phase3_reliability` (`voice-regression-verified.*`) | **Exit 0; 88 tests, 9.815 s.** Includes all previously failing voice-controller paths plus a new waiting-approval/explicit-cancel/minimal-controller regression fixture. |
| `python -m unittest tests.test_bilingual_companion tests.test_tts` (`tts-boundary-final.*`) | **Exit 0; 23 tests, 0.508 s.** Generic Tamil worker errors now also refuse an English-only fallback; English still retains Windows fallback. |
| Local credential-value source scan (`source-privacy-scan.json`) | Exit 0; zero matches in 430 tracked/untracked nonignored source/document files of selected text extensions under 2 MiB. No values printed; not a binary/installer or whole-disk scan. |
| `python scripts/benchmark_personal_reliability.py --mode application --output logs/voice-first/application-final.json` | Exit 0; 100/100 application contract scenarios. Disposable profiles, no live tools/model calls; not speech or general intelligence certification. |
| `python -m pip check` | Exit 0; no broken requirements found. |
| `git diff --check`; `git check-ignore .env logs/voice-first/owner-voice-turbo.json runtime/project-profiles.json` | Exit 0; expected private paths ignored. CRLF conversion warnings only. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File start_asher_live.ps1 -CheckOnly` | Exit 0; configured `cloud_first` / Gemini. Configuration check only, no cloud inference or mic. |
| `python scripts/setup_personal_models.py --multilingual-asr` | Exit 0; pinned public multilingual-small inference assets. |
| `python scripts/setup_personal_models.py --multilingual-asr --asr-size large-v3-turbo` | Exit 0; pinned Turbo assets. Initial CUDA load exposed omitted `vocabulary.json`; allow-pattern corrected and cached download repeated (exit 0), then CUDA load succeeded. |
| `ollama pull qwen3:4b`; `python scripts/evaluate_personal_model.py --model qwen3:4b --output logs/voice-first/qwen3-public-evaluation.json` | Pull exit 0; evaluator exit 1, 4/5 expected tool/schema checks. Clock case failed. Not promoted or trained. |
| `python scripts/check_voice_acceptance.py --run --output logs/voice-first/owner-voice-trial.json` | **Exit 1**; all three expected-command checks failed low confidence. Stop handle completed in 41 ms. No audio/transcripts saved or tool/cloud execution by the script. |
| `python scripts/check_voice_acceptance.py --run --asr-size large-v3-turbo --output logs/voice-first/owner-voice-turbo.json` | **Exit 1**; strong mic signal, English no transcript, Tamil accepted but wrong expected command, mixed detected Hindi/low confidence. Stop handle completed in 31 ms. Owner confirmed hearing all prompts and speaking after beeps. |

Final command: `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`, evidence `logs/voice-first/final-windows.stdout.txt` and `final-windows.exit.txt`: **exit 0; 908 tests in 377.949 s, OK**. Syntax/import checks and the deterministic legacy voice smoke also passed. This final run includes both the optional-loop compatibility fix and the generic Tamil fallback boundary. The earlier 889-test result predates this slice and is not substituted for it. Different full-run durations were not a controlled performance comparison.

## Remaining blockers and next action

**Voice release is not ready.** A live microphone signal is proven, reliable recognition is not. Do not increase gain or lower confidence merely to obtain a green check. Diagnose device/acoustic timing and short bilingual language detection before the next bounded owner-present trial; no further microphone opening was performed after the failed follow-up. Text fallback remains available.

Owner action for optional natural Tamil: accept the model terms and run the hidden-token setup locally, then perform actual generation/listening/latency checks. Do not send credentials in chat. Existing basic fallback must remain labelled honestly. This is separate from fixing microphone recognition.

NOT RUN: natural neural Tamil, 60 quiet/noisy turns, 20 physical interruptions, full duplex/acoustic cutoff, extended AI/render contention and two-hour soak, real active-job/native-approval/coding delegation for the new configuration, owner visual/DPI acceptance, packaging/remote CI. Earlier orb fixture is public/synthetic; no new physical performance acceptance is inferred. Speaker recognition, automatic model training and reinforcement learning remain deferred.

Independent review can assess the code/automated contracts; it must retain the live voice failure and unsupported gates above. Next implementation should focus on recognition diagnosis, not unrelated UI redesign or expanding autonomous permissions.
