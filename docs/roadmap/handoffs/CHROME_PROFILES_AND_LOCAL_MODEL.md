# Existing Chrome profile selection and local-model change

2026-11-24, Asia/Calcutta. Existing checkout `D:\VOICE AI`, branch `feature/p15-personal-operator`, baseline `69493a2a79c79e977b1719acbd47779583dfcb8c`. The tree was already dirty from earlier work. No reset/merge/push, unrelated cleanup, architecture/UI replacement or dependency upgrade. Root PRD and actual launcher, controller, policy, tools, goal projection and tests inspected first.

The owner requested Qwen “6B” and Chrome account selection, then authorized choosing a suitable reasoning model within a roughly 6 GB VRAM budget. Official Qwen3/Qwen3.5 sizes did not provide the requested standard 6B tag. The hardware probe found RTX 4060 Laptop / **8188 MiB dedicated VRAM**; the selection still used a **6144 MiB observed-use budget** to reserve headroom.

## Delivered and limitations

| Area | Result |
|---|---|
| Existing Chrome profiles | Read only bounded local profile-label metadata, resolve an exact name/email/directory, and launch the existing directory with fixed Chrome switches and `about:blank`. No cookies, passwords, profile creation, CDP, browser login automation or credential entry. |
| Choice/continuation | Named requests plus a local chooser and numbered/name follow-up in the existing GoalDialogue/AgentLoop. Selected rows bind a digest of directory/name/account metadata; stale/duplicate/missing selections fail without opening another profile. |
| Permissions/privacy | Local owner workspace only; shared voice/guests cannot enumerate profiles. Existing owner-review handoff remains. Profile tools are hidden from model schemas. Labels may themselves contain personal data and stay in local UI/context; direct account identifiers are not included in structured profile-list evidence. |
| Verification | Separate metadata readback verifies listings. A bounded credential-stripped native-avatar worker attempts exact-profile observation with process and non-Document native-toolbar checks. Generic Chrome presence is insufficient. |
| Real owner test | Actual Windows Chrome opened the locally selected profile; **owner checked and confirmed the correct account**. The native observer did not confirm its avatar, so the backend remained **DISPATCHED_UNVERIFIED**. Human acceptance is recorded separately and does not upgrade the canonical automatic outcome. |
| Local model | Installed and selected **qwen3.5:4b**, digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`, installed size **3,324,173,934 bytes**. Older models retained. |
| Measured memory | With the existing multilingual-small Whisper loaded on CUDA, total GPU-use peak **4346 MiB (4.24 GiB)**; model-reported resident VRAM **3,364,911,840 bytes**, context 8192. The reasoner still replied while ASR was resident. ASR decoded synthetic silence only; not real microphone contention/latency/WER certification. |
| Raw-model quality | Same eight public tool/schema/grounding probes: Qwen3:4b **5/8**, Qwen3.5:4b **5/8**, both returned valid schemas for all eight. This does not prove a general quality improvement or a globally best model. Routine commands retain deterministic handlers; model proposals were never executed. |

The local tag changed from `qwen2.5:3b` to `qwen3.5:4b` only after installation, structured-response and memory tests. All other `.env` values were compared and preserved without logging them. The online Gemini mode/privacy policy did not change. No training/fine-tuning/biometrics. Routine local planning retains the existing bounded context/token/think settings.

## Integration and changed files

- New `asher/tools/chrome.py`: typed local profile listing/opening, strict existing-directory and reparse/hardlink boundaries, exact resolution, stale-choice binding, trusted executable lookup and independent verification. Handler errors have explicit safe codes/messages.
- New `asher/tools/chrome_profile_worker.py`: owned three-second native UIA observation, labels through stdin, stripped cloud credentials, boolean output only, no UI actions/page content.
- `asher/tools/catalog.py`: registers both profile contracts, model visibility disabled.
- `asher/brain/goals.py`: extends existing state with pending Chrome choices; cancellation/session/project boundaries, “ask me which account,” direct labels and ordinals. No second policy or job engine.
- `asher/brain/tool_selection.py`: recognizes profile choosing as the explicit prerequisite of a Chrome-opening request, without permitting unrelated partial app plans.
- New `tests/test_chrome_profiles.py`: metadata/path, identity/ambiguity/staleness, privacy/guest/shared denials, dry-run, native-vs-page evidence and dialogue behavior.
- New `scripts/check_chrome_profile_selection.py`: owner-operated local diagnostic using the real controller/policy and session monitor; temporary ASHER profile, no microphone. Labels appear only in its local window and are excluded from the retained report. No test clicks or confirmations were fabricated.
- New `scripts/benchmark_local_candidate.py`: eight bounded public raw-model probes, optional existing-ASR memory check, no tool dispatch/training/cloud.
- `docs/PERSONAL_COMPANION.md`, this handoff: use instructions and evidence. Ignored `.env` changed one model setting; public weights stay in the existing Ollama cache. No owner memory/browser-profile file was rewritten by ASHER.

## Exact verification

Python below means `.\.venv\Scripts\python.exe -B`. Reports/logs are ignored under `logs/chrome-profiles/`.

| Command / evidence | Observed result |
|---|---|
| Git status/branch/HEAD; source reads; metadata count | Baseline above; four existing Chrome profiles found; no labels or emails printed in agent output. |
| `python -m unittest tests.test_chrome_profiles` initial | Exit 1; 13 tests, 2 failures: missing required dry-run evidence argument and generic coverage rejection of a choose-before-open flow. First correction exposed the registry's explicit evidence requirement for dry-run; fixed with truthful skipped-operation evidence. Bounded follow-up passed. |
| Focused earlier subset (`focused.*`) | Exit 0; 115 tests, 18.417 s. Before the last natural-language cases. |
| `python -m unittest tests.test_chrome_profiles` (`profile-final.*`) | Exit 0; **20 tests, 2.299 s**. Includes stale named follow-up and natural chooser wording. |
| First full `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` (`full-windows.*`) | Exit 0; **949 tests, 182.547 s**, syntax/import and offline smoke. Predates the last two dialogue cases; final result recorded below. |
| `ollama pull qwen3.5:4b` (`qwen35-pull.*`) | Exit 0; public model installed. No account/token/limit bypass. |
| `python scripts/benchmark_local_candidate.py --model qwen3:4b --output logs/chrome-profiles/qwen3-baseline.json` | Exit 1; 5/8 exact tool/grounding checks, all schema-valid; GPU peak 3815 MiB. |
| `ollama stop qwen3:4b` | Exit 0; released only the benchmark model from memory, weights retained. No unrelated process/model shutdown. |
| `python scripts/benchmark_local_candidate.py --model qwen3.5:4b --with-asr --output logs/chrome-profiles/qwen35-candidate.json` | Exit 1; 5/8 exact checks, all schema-valid. Existing small ASR loaded on CUDA, synthetic-silence decode and concurrent reasoner reply succeeded. GPU-budget check passed, as above. Warm probes ~1.1–2.1 s; first observed request 13.788 s includes cold startup. Not controlled p50/p95 or physical voice measurements. |
| Isolated public prompt experiment (`prompt-experiment.json`) | Exit 1; 2/3 formerly omitted read tools proposed after a temporary prompt addition. **No production prompt change**; retained as unresolved routing evidence, not a claimed fix. |
| `python scripts/check_chrome_profile_selection.py --run --output logs/chrome-profiles/owner-profile-trial.json` | **Exit 0; actual owner selection and visual confirmation passed**, Chrome window observed. Backend dispatched_unverified/native_avatar_verified=false. No microphone/cloud or retained label/email report. |
| Model-selection helper (`model-selection.json`) | Exit 0; installed tag/digest checked, changed only `ASHER_OLLAMA_MODEL`; other `.env` values preserved. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File start_asher_live.ps1 -CheckOnly`; config/capability probe | Exit 0; online mode still cloud_first/Gemini, configured local qwen3.5:4b reachable/installed/local weights ready. No cloud inference. |
| Compile checks for new scripts/workers; `git diff --check` | Exit 0; CRLF conversion warnings only. |

Final regression: `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` completed with **exit 0; 951 tests in 393.336 s, OK**, followed by passing syntax/import checks and deterministic offline voice-normalization smoke. Exact output/exit are `logs/chrome-profiles/final-windows.stdout.txt` and `final-windows.exit.txt`. This includes the final 20 Chrome-profile cases. Automated voice fixtures are not physical microphone acceptance.

## Owner instructions

Close the old ASHER instance normally. From `D:\VOICE AI`, use `.\start_asher_live.ps1 -Local` to use Qwen3.5 locally; `-Online` retains Gemini with existing reviewed-context consent. A running process must restart to read the new model setting.

In the owner workspace, type `open Chrome and ask me which account to use`, then choose a displayed label/directory or `the second one`. Alternatively: `open Chrome with the Work profile` (substitute the actual local label). Plain Chrome opening retains its prior behavior. A shared-microphone request may require the existing local-owner review; finish numbered selection in that owner context. Names/ordinals are not permission grants and do not cross sessions/projects.

The live owner confirmed the selected Chrome account. Automatic avatar verification remains unsupported for the observed host UI, and credentials/login/MFA remain owner tasks. This selects existing Chrome profiles, not Google website accounts within a shared profile. Source checkout verified; no installer rebuild/frozen-worker acceptance, full microphone/noisy-room test, sustained model/audio/orb contention or long soak was performed.

Rollback only the local tag if desired: set `ASHER_OLLAMA_MODEL=qwen2.5:3b` in the local `.env`, then restart. The prior weights remain installed; do not delete memory/profiles or replace the environment.

## Primary references

- [Ollama Qwen3.5:4b](https://ollama.com/library/qwen3.5:4b) and [Qwen's model card](https://huggingface.co/Qwen/Qwen3.5-4B): exact family/tag; vendor scores are not this laptop's measurements.
- [Chromium profile-directory switches](https://github.com/chromium/chromium/blob/main/chrome/common/chrome_switches.h): existing-directory selection and ignore-missing switch.
- [Chromium user-data layout](https://chromium.googlesource.com/chromium/src/+/master/docs/user_data_dir.md) and [native avatar implementation](https://github.com/chromium/chromium/blob/main/chrome/browser/ui/views/profiles/avatar_toolbar_button.cc): profile/native UI boundaries. No private debugging or cookie extraction surface used.
