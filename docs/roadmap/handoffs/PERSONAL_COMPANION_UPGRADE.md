# Personal companion upgrade: implementation and verification

Implemented 2026-11-23; final verification confirmed 2026-11-24, Asia/Calcutta. Existing checkout `D:\VOICE AI`; branch `feature/p15-personal-operator`; baseline HEAD `69493a2a79c79e977b1719acbd47779583dfcb8c`. The implementation is in the working tree, not HEAD alone. No commit, push, merge, reset or unrelated cleanup was performed.

The owner authorized implementing the proposed upgrade areas while retaining the earlier instruction **not to train now**. Root PRD and existing preferences/memory, controller, job/routine, voice, screen-policy, storage and UI sources were inspected first. Existing SQLite memory/preferences, AgentLoop, typed registry, session checks, approvals, cancellation and native desktop guards are reused. There is no second orchestration or permission engine.

## Implemented versus remaining

| Area | Implemented | Acceptance limit |
|---|---|---|
| Personal profile | Existing memory records, scoped fields, exact native approval, update/delete/provenance, local context/style hints | Owner must set real preferences. Language/pronunciation facts are not new ASR/TTS language support. |
| Experience | Opt-in bounded journal in existing DB, pending review, 30-day expiry, explicit correction/delete/promotion to memory | Selected local owner text only; not every input or microphone stream. Known cloud-derived context pauses collection. |
| Local semantic recall | EmbeddingGemma, scoped ACL/TTL filtering, fingerprint invalidation, CPU path, incremental 100-record indexing, keyword fallback | Measured on a synthetic two-memory example, not certified retrieval accuracy across all owner data. |
| Review UI | Memory card, source-bound correction review, export, routine/notification controls, native request dispatch | Offscreen behavior tested; real Windows Hello and owner DPI/visual acceptance remain owner checks. Cinematic design untouched by this slice. |
| Personal routines | Stored typed allowlisted steps, full-snapshot approval, digest recheck and normal per-step policy | One to five low-risk supported steps; consequential actions are not silently included. |
| Proactive assistance | Persisted local reminders/daily UI briefing, lock/session guard, transactional due claim, passive plaintext banner over workspace or immersive mode, no automatic tool/TTS execution | App/runtime must be alive; best-effort banner delivery, no OS service or guaranteed unattended wake. |
| Voice/health | Optional Kokoro female backend, two CPU threads, actual PCM envelope, cancellable owned output stream, Windows female fallback, composite health/local startup check | API playback/stop tested; audibility, acoustic interruption, microphone/wake/WER and noisy-room quality unverified. |
| Screen assistance | Selected-window identity, existing desktop/integrity guard, credential-title/password-control refusal, approval before capture, local vision, no raw-image persistence/tools | Developer-owned public Qt demo tested; not a real owner approval or personal-window acceptance. Returned analysis remains unverified. |
| Future training | Local reviewed DPO-format pairs, deduplication, exact-prompt split, local candidate evaluator, no automatic promotion | **No training/adapter deployment enabled.** Raw Qwen baseline failed 2/5 cases; tool-name/schema checks are not a complete quality/safety benchmark. |

## Scope and data safety

The starting tree was already dirty in earlier continuity/reliability files, requirements/runners and several UI styling/workspace paths. `apps.json` and an independent continuity review were untracked. Those were preserved. Additional unrelated `asher/ui/web_chat/style.css` changes appeared during this task and were not edited here.

This slice changes `asher/storage.py` (additive schema 9), `asher/memory/retrieval.py`, additive controller/routing/adapter integration, `asher/voice/{tts,playback,runtime}.py` and the Memory view. New code: `asher/personal/{store,service,screen}.py`, `asher/memory/semantic.py`, `asher/voice/neural_tts.py`, `asher/ui/views/personal_panel.py`, the optional requirements file, model-setup/evaluation scripts, three test modules and these documents. Existing dirty files include earlier work, so their total Git diffs are not solely this upgrade.

The ignored `.env` changed only `ASHER_VOICE_PROFILE` to `asher_female_neural`. Keys were not printed/copied or altered. Experience capture remains off until owner approval; actual owner preferences were not invented. Public models were downloaded to the existing private runtime/Ollama cache, not Git. No owner database examples, personal screenshots, microphone recordings, messages or private Gemini requests were used for live checks. `.gitignore` excludes reviewed `learning-*.jsonl` exports at any depth, and README links to the new user guide.

New dependencies were limited to the optional local speech/screen feature: kokoro-onnx 0.6.1, espeakng-loader 0.2.4, phonemizer 3.6.0, attrs 26.1.0, dlinfo 2.0.0 and Pillow 12.3.0. Existing NumPy 2.5.2 and ONNX Runtime 1.31.1 were reused. No dependency-wide upgrade or Torch/training framework was installed. Optional redistribution needs upstream model/wrapper/dependency license review; no new packaged release was built.

## Exact commands and observed results

All evidence/helpers are ignored under `logs/personal-upgrade/`. Unit fixtures do not establish real Windows Hello, acoustic performance or owner acceptance.

| Command / evidence | Result |
|---|---|
| Initial `git status --short`, branch/HEAD and source/document reads | Baseline above, dirty work preserved; no AGENTS.md found. |
| `python -B -m unittest -v tests.test_personal_companion` | Initial **12 tests, exit 1**: one fixture incorrectly expected an internal routing flag after safe-context filtering. Corrected to test actual local profile inclusion/cloud exclusion. |
| First focused eight-module suite (`focused-first.*`) | **Exit 0; 119 tests, 26.746 s, OK**. |
| Expanded focused suite (`focused-second.*`) | **Exit 0; 143 tests, 27.869 s, OK**. |
| Later focused suite (`focused-final.*`) | **Exit 0; 147 tests, 28.780 s, OK**. |
| New-feature-only expanded run (`new-features-final.*`) | Initial exit 1 / 24 tests: fixture assumed an old pending approval survives a superseding request; existing controller correctly invalidates it. Fixture corrected; subsequent full suites passed. |
| Privacy/continuity subset (`privacy-final.*`) | **Exit 0; 58 tests, 18.378 s, OK**, including cloud-derived-context exclusion. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` (`full.*`) | **Exit 0; 868 tests, 174.563 s, OK**, syntax/import and offline voice smoke passed. |
| Same full runner after truthful briefing-count fix (`full-final.*`) | **Exit 0; 869 tests, 172.385 s, OK**. |
| Final full runner (`regression-final.*`) | **Exit 0; 873 tests, 149.275 s, OK**, including final provenance, incremental-indexing, known-command latency bypass and optional-store-failure regressions; compile and offline voice smoke passed. Existing WebEngine profile-release warnings remain. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` after the passive reminder banner correction (`verified-final.*`) | **Exit 0; 873 tests, 146.243 s, OK**. Includes plaintext, visibility and mouse-transparency assertions for the reminder banner; syntax/import and offline voice smoke passed. Existing WebEngine profile-release warning remains. This is the final source verification run. |
| Final new-feature subset (`core-final.*`, before the last optional-store-failure case) | **Exit 0; 28 tests, 9.178 s, OK**. The final 29 new-feature tests are covered by the full 873-test result above. |
| `python -B -m pip check` | **Exit 0**, no broken requirements found. |
| `python -B -m compileall -q asher scripts/setup_personal_models.py scripts/evaluate_personal_model.py`; `git diff --check` | Exit 0; existing CRLF conversion warnings only. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File start_asher_live.ps1 -CheckOnly` | **Exit 0**; configured cloud-first Gemini route reported, no app/microphone launch. This checks configuration, not cloud connectivity. |
| `python -B -m pip install -r requirements-personal.txt` | Exact packages installed individually during capability discovery; pinned replay file supplied. No existing-package upgrades required. |
| `ollama pull embeddinggemma`; `ollama pull qwen2.5vl:3b` | **Both exit 0**; public local inference models, not fine-tuning. Individual pull logs/exit files retained. |
| `python -B scripts/setup_personal_models.py --voice` | **Exit 0**, both assets verified against release size/digest. Public `asset-manifest.json` in runtime `models/kokoro`; no user recordings. |
| `python -B logs/personal-upgrade/live_neural_voice.py` | **Exit 0**. Actual 24 kHz Kokoro/af_heart playback through TTSManager. Load 1.702 s; first generation 3.196 s for 2.158 s audio; warm playback callback 0.887 s; cancelled handle completed 0.036 s after Stop. These are single controlled measurements, not p50/p95 or acoustic cut-off measurements. No microphone opened. |
| `python -B logs/personal-upgrade/live_vision_demo.py` | **Exit 0**. Native capture of developer-owned public Qt fixture (875×413), local model answered blue/yellow and test number 42; 17.265 s including capture/analysis. No personal window or cloud use; not a real owner-auth acceptance. |
| `python -B logs/personal-upgrade/live_semantic_memory.py` | Initial indexing timed out at 8 s; a bounded cold-index allowance of 30 s also timed out on the default/GPU path. No indefinite retries. The final two-thread CPU path **exited 0**, indexed two synthetic memories and retrieved `plant care` for `watering guidance for indoor greenery`, score 0.6676. `live-semantic-memory-cpu.*`; default-path failures retained. This isolates a working configuration, not a proven GPU-driver root cause. |
| `python -B scripts/evaluate_personal_model.py --model qwen2.5:3b --output logs/personal-upgrade/local-model-evaluation.json` | **Exit 1, 3/5 public cases passed**. Direct LLM wrongly proposed screenshot for Calculator, and prepare-chat instead of clarification for an incomplete message. No proposals executed; no model trained/promoted. Normal application deterministic handlers cover these known commands independently. |
| Existing `scripts.profile_backup.backup` with the discovered active runtime as source and a new private sibling destination | **Exit 0**, while no Python/ASHER runtime was running. SQLite backup/integrity/hash checks completed; only database/catalog copied to `%LOCALAPPDATA%\ASHER-private-backups\pre-personal-schema9-20261123-be692d74`. No contents printed/uploaded, no recordings/models/`.env` copied and no source data changed. `profile-backup.*`. |

For exact focused commands, the final broad subset was:

```powershell
.\.venv\Scripts\python.exe -B -m unittest -v tests.test_personal_companion tests.test_personal_voice_screen tests.test_personal_review_ui tests.test_preferences tests.test_project_memory tests.test_conversation_continuity tests.test_reviewed_cloud_context tests.test_ui_adapter tests.test_ui tests.test_tts tests.test_everyday_workflow_continuations
```

## Security/failure tests exercised

Opt-in default, exact approval and stale source/dataset rejection; guest/project isolation; secret/security-instruction rejection; cloud/speech capture exclusion and cloud-context provenance; expiry, deletion, migration/reopen; semantic-vector deletion/invalidation and incremental indexing; known-command inference bypass; disallowed routine tools and full preview; atomic reminder claim/reopen, truthful failed/unverified briefing; plain-text UI and existing dispatch; missing voice fallback/stream cleanup/cancel; selected-window identity change, missing device proof, credential title/password control, missing vision model/no-cloud behavior; held-out-only evaluation and no tool execution/training. Storage faults in optional capture preserve the completed assistant reply rather than masking it.

## Remaining gates and next action

- **Owner action:** restart source ASHER, use Memory → Personal profile and learning, approve your own profile/capture choices through real Windows Hello. No credential or PIN should be sent to this coding agent.
- **Rollback:** schema 9 is additive and migration/reopen tests pass. The private pre-upgrade backup above is available; an old binary may require restoring it into a new profile rather than opening schema 9. No owner-profile restore or destructive replacement was performed.
- **NOT RUN / UNVERIFIED:** real owner-auth flow for these new actions, physical microphone/wake/ASR/room trials, acoustic barge-in/full duplex, owner judgment of female-voice quality, high-DPI/keyboard acceptance of the new card, real-owner schedule after lock/sleep/reboot, extended memory/GPU soak, installer rebuild/upgrade and remote CI. Existing WebEngine profile-release warnings remain.
- **Not enabled:** model training, self-modifying code, model promotion, voice biometrics, always-on screenshots, unattended consequential routines or silent cloud history sharing.
- **Existing external gate:** Antigravity project-picker limitations and actual WhatsApp recipient/send acceptance remain as documented in the everyday-workflow handoff. This upgrade does not invent unsupported adapters.
- **Privacy:** new personal data stays local. Existing reviewed Gemini sharing is a separate explicit path; owner approval does not change provider data terms. Unpaid Gemini should not receive personal/confidential material.

See [the user guide](../../PERSONAL_COMPANION.md) for controls and exact commands. The upgrade implements the local learning foundation and optional inference features; it is not a claim that ASHER now understands every task or improves its model weights by itself.
