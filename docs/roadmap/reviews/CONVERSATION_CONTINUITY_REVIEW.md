# Independent Review — Conversation Continuity & Local Memory

**Verdict: PASS WITH RISKS — Minor issues remain**

**Review Date:** 2026-11-22\
**Reviewer:** Antigravity (Independent Reviewer)\
**Workspace:** `D:\VOICE AI`\
**Branch:** `feature/p15-personal-operator`\
**Baseline Commit:** `69493a2a79c79e977b1719acbd47779583dfcb8c`\
**Mode:** Read-only audit; no production source or tests were modified during this review.

---

## 1. Executive Summary & Verification Overview

Codex reported that conversation-continuity improvements, local memory persistence, Ollama restoration, and test fixture corrections were completed with:
- Full Windows suite: 786 tests passing, exit 0.
- Focused continuity suite: 150 tests passing, exit 0.
- Combined continuity/UI suite: 177 tests passing, exit 0.
- Ollama v0.40.17 and `qwen2.5:3b` restored and active.
- Real local conversation tests passed without cloud calls.

Each of these claims was independently tested and verified on the Windows 11 host (`build 26300`):

| Check / Test Target | Codex Claim | Independent Run Result | Execution Time | Status |
| :--- | :---: | :---: | :---: | :---: |
| **Focused Continuity Suite** (10 modules) | 150 passed | **150 passed**, exit 0 | 27.473 s | **VERIFIED** |
| **Combined Continuity + UI Suite** (12 modules) | 177 passed | **177 passed**, exit 0 | 26.233 s | **VERIFIED** |
| **Complete Windows Test Suite** (`run_tests.ps1`) | 786 passed | **786 passed**, exit 0 | 136.315 s | **VERIFIED** |
| **Offline Voice Normalization Smoke** (`test_voice_accuracy.py`) | Passed | **Passed**, exit 0 | Included | **VERIFIED** |
| **Ollama Service & Model Verification** | v0.40.17 / `qwen2.5:3b` | **Running on 127.0.0.1:11434**, ID `357c53fb659c` (1.9 GB) | Live curl / API | **VERIFIED** |
| **Live Local Conversation Probe** (`live_local_continuity.py`) | 0 cloud calls | **5 turns passed, 0 cloud calls**, trap intact | 12.144 s | **VERIFIED** |
| **Live Multi-turn Clarification & Inspection** | Workflow working | **Verified against real `D:\VOICE AI`** | Live probe | **VERIFIED** |

---

## 2. Detailed Findings Against Required Checks

### 1. Goal Retention During Multi-Turn Conversation
- **Observed Behavior:** `GoalDialogue` maintains an `IdeaContext` keyed by `(session_id, scope)`. When a project inspection or multi-turn clarification is initiated, `state.inspection_goal` and `state.inspection_target` preserve the user's intent across conversational turns until an exact target is resolved and approved.
- **Evidence:** Tested in `tests/test_conversation_continuity.py::test_prefixed_folder_reply_and_later_followup_keep_inspection_goal` and `test_unknown_name_keeps_goal_until_exact_path_is_supplied`. Multi-turn turns preserve the pending goal even when follow-up phrases ("open it", "understand it") are used.

### 2. "Inspect Your Project" → "Voice AI" Clarification Workflow
- **Observed Behavior:**
  1. *Turn 1:* User says `"ASHER, inspect your own project"`. ASHER replies: `"Which folder should I inspect? Give its name under an approved root or its full path."`
  2. *Turn 2:* User says `"Voice AI"`. Under `$env:ASHER_ALLOWED_ROOTS="D:\VOICE AI"`, `GoalDialogue._inspection` matches the compact name against allowed roots (`compact("Voice AI") == compact("VOICE AI")`), plans `files.inspect_project` with `path="D:\VOICE AI"`, and pauses with status `WAITING_OWNER` and confirmation prompt `"An exact local preview must be approved"`.
  3. *Turn 3:* Owner approves with strong authentication (`device_authenticated=True`). Result executes `files.inspect_project`, independently verifies the inventory and README snapshot, and returns `ActionOutcome.VERIFIED` with directory items (`ASHER_PRD.md`, `README.md`, etc.) and README excerpt.
  4. *Turn 4:* User asks `"What were you saying?"`. ASHER repeats the exact inspection result directly from working memory (`provider='local-context'`).
- **Evidence:** Independently verified via live Python probe against `D:\VOICE AI`.

### 3. "What Were You Saying?" Previous Response Retrieval
- **Observed Behavior:** In `asher/agent/controller.py:598`, queries matching `{"what were you saying", "what were we discussing", "repeat your last reply"}` query `working_memory.recent(session.session_id, limit=20, project_id=scope)` for the latest assistant-role turn. Approved tool results are recorded into working memory upon completion (`controller.py:922`), allowing "What were you saying?" to repeat both conversational model answers and verified tool outcomes without requiring a new model call.
- **Evidence:** Tested in `live_local_continuity.py` (returned in 0.015 s, `provider='local-context'`) and unit tests.

### 4. Conversational Continuity Across Permitted Wake Activations
- **Observed Behavior:** In `asher/voice/runtime.py:1418`, when `ASHER_SHARED_VOICE="1"`, `VoiceRuntime._authenticate_speaker` preserves and reuses `self._shared_conversation_session` across wake-word activations as long as the session remains active in `self.controller._active_session(session)`. When `runtime.stop()` is invoked, the session is invalidated and its working dialogue is cleared.
- **Evidence:** Verified in `test_conversation_continuity.py::test_wake_reuses_restricted_session_and_stop_clears_only_its_context`.

### 5. Persistent Local Memories and Preferences Across Restarts
- **Observed Behavior:** `MemoryStore` and `PreferenceStore` persist to SQLite database tables. In `test_saved_memory_correction_deletion_and_reopen_stay_local` and `test_preferences_persist_and_newer_feedback_supersedes_old_style`, destroying the controller and instantiating a fresh `CompanionController` from disk successfully retrieves saved facts and learned style guidance.
- **Evidence:** Verified across multiple isolated SQLite reload tests.

### 6. Memory Corrections Supersede Outdated Information
- **Observed Behavior:**
  - *Preferences:* In `asher/preferences/store.py:284`, `prompt_hints` groups feedback kinds by dimension (`brevity`, `directness`). A newer feedback entry (e.g. `more_detailed`) replaces an earlier conflicting one (`shorter`) on the same dimension.
  - *Memories:* Explicit `memory_store.update()` modifies the existing record.
  - *Tool Confirmations:* In `asher/agent/controller.py:761`, correcting a pending inspection target revokes the prior waiting confirmation via `self.loop.reject(active.waiting_confirmation_id, session)` before creating a new confirmation for the corrected target.
- **Evidence:** Verified in `test_preferences_persist_and_newer_feedback_supersedes_old_style` and `test_correction_before_approval_revokes_original_target`.

### 7. Private Context and Memory Cloud Isolation
- **Observed Behavior:**
  - In `asher/agent/controller.py:647`, whenever `local_conversation` is non-empty or a contextual goal turn is processed, `context['requires_local_context'] = True` is set.
  - In `asher/brain/providers.py:712`, `HybridPlanner.plan` checks `if context.get('requires_local_context') and not provider.offline:`. Any cloud provider is immediately bypassed, recording `status: 'blocked_private_context'` and `latency_ms: 0`.
  - If the local provider fails or is unavailable, the planner returns a fallback response: *"This request needs local conversation or memory context, but the local model is unavailable. Your private context stayed on this computer."* Under no circumstances does it fall back to cloud reasoning.
  - In `asher/brain/routing.py:safe_context`, `local_memory` and `local_conversation` are only populated when `local=True`. For cloud requests, those keys are excluded entirely.
- **Evidence:** Verified live with `CloudTrap` in `live_local_continuity.py`. Cloud trap recorded **0 calls**.

### 8. Local Qwen / Ollama Reasoning Routing
- **Observed Behavior:** Ollama v0.40.17 is installed, active on `127.0.0.1:11434`, with model `qwen2.5:3b`.
- **Live Performance Observed:**
  - First turn (cold load into memory): 9.888 s.
  - Turn 2 ("What app idea did I choose?"): 0.680 s (recalled plant watering reminder).
  - Turn 3 ("Actually, change the idea to a book reading tracker"): 0.829 s.
  - Turn 4 ("What app idea are we working on now?"): 0.650 s (recalled book reading tracker).
  - Turn 5 ("What were you saying?"): 0.015 s (`local-context`).
- **Evidence:** Recorded in `logs/continuity/blockers/live-local-results.json` and reproduced live during review.

### 9. Project, Guest, and Shared-Microphone Permission Boundaries
- **Observed Behavior:**
  - *Guest Sessions:* `guest_actor()` has `Role.GUEST` and `AuthMethod.NONE`. Attempting to inspect project folders or access files fails closed (`ActionOutcome.FAILED`, `"Guests cannot access private data or tools"`).
  - *Shared Microphone:* Sessions created via `create_shared_voice_session()` have `Role.GUEST` and `AuthMethod.SHARED_LOCAL`. In `asher/security/policy.py:76`, shared capabilities are strictly restricted to `{"open_app", "close_app", "media", "public_web", "public_system", "screenshot", "computer_control", "security"}`. Access to private files (`private_files`) is denied. Furthermore, `controller.py:655` restricts memory retrieval to `Role.OWNER` and `Role.TRUSTED`, preventing shared microphone sessions from querying owner memories.
- **Evidence:** Verified via live Python probe and unit test `test_guest_inspection_cannot_gain_owner_permissions`.

### 10. Three Previously Failing UI Tests & SAPI Fixture Cleanup
- **Investigation of Previous Failures:**
  1. `test_companion_window_toggle_restores_fullscreen_workspace` and `test_fullscreen_is_scoped_to_companion_mode`: Failed because tests called `_set_companion_mode(True)` without `manual=True`. In automatic mode, an idle status tick (mic inactive, no running task) automatically reverts to workspace mode. Updated fixture to call `_set_companion_mode(True, manual=True)` matching user manual invocation.
  2. `test_reauthentication_control_and_expired_status_are_workspace_only`: Intermittent failure caused by the window's 500 ms periodic timer triggering during test execution. Fixed by calling `window._timer.stop()` during the mock assertion window.
  3. SAPI Driver Shutdown Hang: `CompanionDesktopController` in `test_ui_adapter.py` initialized the real Windows SAPI5 driver (`pyttsx3`). When unittest shut down, the SAPI thread in `startLoop` deadlocked waiting for COM events, hanging the Python process. Fixed by substituting `RecordingProvider` and registering explicit `tts.close(wait=True)` and `adapter.close()` cleanups.
- **Evidence:** `tests.test_ui_adapter` passes 18 tests in 1.8 s. `tests.test_companion_mode` and `tests.test_ui` pass 27 tests in 3.1 s. Full runner exits cleanly with code 0 without hanging.

### 11. Complete Test Suite Execution
- **Run Command:** `powershell -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1`
- **Result:**
  - Python syntax/import compilation: PASSED.
  - Full unittest suite: **786 tests passed in 136.315 s, OK**.
  - Voice accuracy normalization smoke: **16/16 test cases PASSED**.
  - Process exit code: **0**.

### 12. Regressions Check (Cinematic UI, Tools, Emergency Stop)
- Cinematic UI contracts (`tests/test_cinematic_corrections.py`): 23/23 tests pass.
- Tool permissions: Protected paths, symlinks, and hardlinks remain rejected (`test_outside_root_and_hardlinked_documentation_are_denied`).
- Emergency Stop: `controller.emergency_stop()` triggers `goal_dialogue.cancel_inspections()`, halts running plans, and resets pending multi-turn goals.

---

## 3. Security & Privacy Review

1. **Strict Cloud Quarantine for Contextual Requests:** The implementation enforces a hard routing barrier. Any conversation with history or active dialogue context sets `requires_local_context = True`, which unconditionally skips all non-offline providers. The user's private conversational history and stored personal memories never leave the local machine.
2. **README Secret Redaction:** In `asher/tools/files.py:157`, `_project_snapshot` inspects `README.md` contents using `contains_prohibited_secret(text)`. If secret-like tokens (`password=...`, API keys, bearer tokens) are detected, the excerpt is withheld from the model context.
3. **Target Revocation on Correction:** If an owner is prompted to approve a project inspection and subsequently corrects the path before confirming, the original confirmation ID is immediately invalidated. Approving the stale confirmation ID fails closed.
4. **Guest/Shared Boundary:** Shared microphone mode grants temporary spoken access to public controls only. It cannot read owner files, inspect directories, or query stored memories.

---

## 4. Hardware Checks (Spoken / Audio Device Verification)

Physical audio capture and output devices were queried on the host via `sounddevice.query_devices()`:
- Input: `Microphone Array (Realtek(R) Audio)` (MME / DirectSound / WASAPI).
- Output: `Speakers (Realtek(R) Audio)` (MME / DirectSound / WASAPI).

Because this audit is conducted by an autonomous agent in a headless/automated environment without a human operator speaking into the microphone or listening to speaker output, interactive voice and biometric hardware checks are marked **NOT RUN**.

### Exact Manual Instructions for Hardware Verification:

1. **Environment Setup:**
   ```powershell
   cd 'D:\VOICE AI'
   $env:ASHER_ALLOWED_ROOTS = 'D:\VOICE AI'
   .\start_asher_live.ps1 -Local
   ```
2. **Wake-Word Activation & Multi-Turn Spoken Discussion:**
   - Speak: *"Hey Asher, I have an idea for a plant watering reminder app."*
   - Verify: Orb activates, transitions to Listening → Thinking → Speaking, and speaks a response.
   - Speak: *"Hey Asher, what app idea did I choose?"*
   - Verify: ASHER recalls the plant watering reminder app.
3. **Spoken Correction:**
   - Speak: *"Hey Asher, change the idea to a book reading tracker instead."*
   - Follow up: *"Hey Asher, what app idea are we working on now?"*
   - Verify: ASHER confirms the book reading tracker.
4. **Direct Recall ("What were you saying?"):**
   - Speak: *"Hey Asher, what were you saying?"*
   - Verify: ASHER repeats the prior response verbatim.
5. **TTS Playback & Barge-in Interruption:**
   - Ask for a long explanation: *"Hey Asher, explain how binary search works in detail."*
   - While ASHER is speaking, press `Ctrl+Shift+Space` or click the Stop button in the HUD.
   - Verify: Speech stops immediately, no trailing audio plays, and UI returns to Standby.

---

## 5. Identified Risks & Non-Blocking Observations

1. **Uncommitted Working-Tree Slice:** The changes currently reside uncommitted on `feature/p15-personal-operator`. They should be staged and committed cleanly with descriptive commit metadata.
2. **First-Turn Cold Model Latency:** When Ollama loads `qwen2.5:3b` from disk into memory, the initial response latency is ~9.9 s. Subsequent responses are consistently sub-second (~0.6 s to 0.8 s). This is normal local model weight loading behavior, but users should be aware that the initial turn takes a few seconds.
3. **Offscreen Qt Diagnostic Warnings:** During unittest runs, minor warnings regarding Qt font databases, offscreen GPU profiles, or COM teardown (`0x80010012`) appear on stderr. These are standard headless Qt/Windows test diagnostics and do not indicate application logic failures (all 786 tests pass).
4. **Temporary Installer Leftover:** `%TEMP%\ASHER-OllamaSetup.exe` (~1.8 GB) remains in the user temp directory from the initial Ollama restoration. It can be safely deleted manually.

---

## 6. Final Verdict

### **PASS WITH RISKS — Minor issues remain**

**Justification:**
All functional requirements, privacy protections, security boundaries, and continuity capabilities have been thoroughly verified. The test suites are 100% green (786/786 tests pass, exit 0), local Ollama Qwen 2.5:3b reasoning operates with zero cloud leakage, multi-turn goals and corrections work accurately, and previous test hangs in SAPI/UI suites have been resolved. The verdict is designated **PASS WITH RISKS** solely due to:
1. Working-tree slice is currently uncommitted on `feature/p15-personal-operator`.
2. Live physical microphone/speaker hardware checks are marked **NOT RUN** and require manual confirmation by the physical user.
3. Incidental temp installer cleanup is pending.

No blocking defects remain.
