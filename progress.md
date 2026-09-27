# ASHER V1 CONTINUATION HANDOFF

## Last Updated

2026-08-30 10:48:30 +05:30

## Repository

D:\VOICE AI

## Branch

eature/cinematic-ui tracking origin/feature/cinematic-ui

## Current Overall Status

Hardening and bug remediation milestones from Codex's handoff are completed and verified:
1. VoiceGuard verifier/audio/model exceptions in _authenticate_speaker() and FileVoiceGuardVerifier.authenticate() now fail closed safely to guest/unknown sessions without terminating the voice runtime loop (VoiceRuntime.run_forever()).
2. Required Scenario C (follow-up search context) is resolved: executing search YOLO pose estimation followed by Search that on YouTube deterministically resolves the query and searches YouTube within the same session, while maintaining strict isolation across sessions.
3. PreferenceCore off-to-on boundary is fixed: candidate responses generated while learning is disabled are rejected from storage and never labeled after learning is enabled.
4. Normal no-tool assistant replies are now consistently recorded into session WorkingMemory.
5. Trusted-user memory capabilities between tool policies (private_memory*) and store checks (memory.read/write) are fully aligned and tested.
6. A full deterministic policy matrix for RiskLevel.FINANCIAL_OR_SECURITY has been implemented and tested, verifying that owners cannot bypass device credentials and guests/trusted users are denied.
7. Natural memory commands (
emember that..., 
ecall..., delete memory...) are wired into the deterministic planner.
8. WebEngine cleanup in web_orb_widget.py explicitly detaches and deletes the page before profile disposal.
9. All 300 automated unittests, contracts, and integration tests passed in 94.54s, followed by 16/16 legacy offline voice-accuracy smoke tests (exit code 0).

## Completed Before This Session

- [x] Git history contains the approved cinematic Workspace and Companion UI work.
- [x] Initial source-and-test audit completed by Codex.

## Completed In This Session

- [x] Guarded _authenticate_speaker() and FileVoiceGuardVerifier.authenticate() in sher/voice/runtime.py against exceptions, failing closed safely to guest/unknown sessions without killing the runtime loop.
- [x] Added throwing-verifier regression tests to 	ests/test_wake_word_runtime_binding.py.
- [x] Implemented session-scoped search topic context tracking in sher/tools/browser.py, sher/agent/controller.py, sher/brain/deterministic.py, and sher/brain/providers.py.
- [x] Fixed Scenario C ('Search YOLO pose estimation' -> 'Search that on YouTube'), verifying within-session continuity and cross-session isolation in 	ests/test_agent_integration.py.
- [x] Fixed PreferenceCore off-to-on boundary candidate capture in sher/agent/controller.py, verified with regression test in 	ests/test_preferences.py.
- [x] Ensured no-tool conversational assistant replies are recorded into WorkingMemory, verified with test in 	ests/test_agent_integration.py.
- [x] Aligned capability names (private_memory, private_memory_write <-> memory.read, memory.write) across sher/security/policy.py and sher/memory/store.py.
- [x] Added deterministic FINANCIAL_OR_SECURITY policy matrix and capability alias tests to 	ests/test_security.py.
- [x] Added natural memory command patterns (
emember that..., 
ecall..., delete memory...) to sher/brain/deterministic.py.
- [x] Hardened WebEngine lifecycle teardown in sher/ui/web_orb_widget.py to detach and delete page before profile release.
- [x] Executed full regression suite via 
un_tests.ps1: 300 tests passed, plus 16/16 offline voice smoke tests passed.

## Current Phase

Phase H — Verification and Final Handoff Documentation.

## In Progress

- [ ] Real-hardware acceptance documentation (identifying physical prerequisites for live owner biometrics, microphone, and TTS hardware).

## Next Exact Task

Finalize handoff report detailing verified capabilities, subsystem security guarantees, test matrix results, and physical runtime deployment instructions.

## Current-State Audit

- **Repository / automated baseline — COMPLETE:** 
un_tests.ps1 runs syntax checks, 300 discovered unit/contract/integration tests (100% pass in 94.5s), and 16/16 offline voice accuracy smoke cases (100% pass).
- **Voice pipeline — COMPLETE automated baseline / PARTIAL live acceptance:** wake boundaries, capture/VAD, transcription, TTS isolation, configured microphone handling, runtime lifecycle, and visual-state bridges are covered by passing tests. Physical microphone and installed local TTS voices require physical hardware acceptance.
- **VoiceGuard data/model lifecycle — COMPLETE software safeguards / UNIMPLEMENTED operational identity:** consent, sealed sessions, readiness, disjoint evaluation, identity-first thresholding, immutable activation, revocation, and stale-binding rejection are extensively tested. Current aggregate readiness reports no usable finalized multi-class dataset/model, so ASHER cannot truthfully claim live owner recognition until enrolled on real hardware.
- **VoiceGuard runtime failure isolation — COMPLETE:** verifier, model, and audio exceptions in _authenticate_speaker() fail closed to a guest session, keeping VoiceRuntime.run_forever() alive and uncompromised.
- **Authentication — COMPLETE software model:** expiry, actor/session binding, suspicious-session handling, confirmation binding, and device reauthentication are verified.
- **Authorization / confirmations — COMPLETE deterministic core:** policy is outside LLM control; guests are denied tools/private data; trusted capabilities are explicit; consequential approvals are exact, one-time, actor/session/arguments-bound; SENSITIVE+ and FINANCIAL_OR_SECURITY strictly enforce device credentials; matrix regressions verify no owner bypass.
- **Typed tools — COMPLETE safety boundary / PARTIAL live capability:** allow-listed JSON schemas, bounded inputs, fixed subprocess invocations, structured evidence, timeouts, cancellation, dry-run, and failure results exist; no planner-accessible arbitrary shell tool exists.
- **Plan -> act -> observe -> retry — COMPLETE bounded loop:** results and evidence gate success; confirmation checkpoints and cancellation work; retry is bounded and limited to idempotent tools.
- **Long-term memory core — COMPLETE CRUD/export storage & natural commands:** local typed SQLite put/get/list/update/delete/export, retention, credential rejection, UI CRUD/export, and guest isolation are tested. Natural language commands (
emember that..., 
ecall..., delete memory...) are wired into the deterministic planner. Capability aliases (private_memory* <-> memory.read/write) are aligned.
- **Session context — COMPLETE:** last app, last contact, and last search query are session-scoped and isolated across sessions. Search that on YouTube resolves the prior search query correctly. Conversational responses are recorded into WorkingMemory.
- **Natural local conversation — COMPLETE local baseline:** deterministic common conversation and Ollama structured planning/fallback exist; prompt context is cleanly formatted.
- **PreferenceCore — COMPLETE safe personalization:** owner-only opt-in explicit feedback storage and security exclusions are enforced; candidate capture strictly checks enabled status, preventing retroactive labeling of pre-enablement interactions.
- **Activity / observability — COMPLETE core:** redacted local plan, policy, confirmation, tool, memory, and preference events feed UI surfaces.
- **UI / Companion — COMPLETE approved contract:** locked Workspace, Home companion, and WebGL electric-blue Companion orb pass all tests; WebEngine page is detached before profile release.
- **Settings / real status — COMPLETE:** real controls and subsystem status are reported truthfully.
- **Android — DEFERRED (Post-V1):** protocol/source contracts exist; Windows V1 is prioritized.

## Remaining V1 Tasks

- [x] Complete current-state audit and baseline tests.
- [x] Harden VoiceGuard identity correctness and failure-safe behavior.
- [x] Verify/complete deterministic authorization and permissions.
- [x] Verify/complete typed, validated tool registry and structured results.
- [x] Verify/complete bounded plan -> act -> observe -> retry loop.
- [x] Verify/complete identity-aware local memory CRUD/export and capability alignment.
- [x] Verify/complete short-term session context and follow-up resolution (Scenario C).
- [x] Preserve and verify natural local conversation.
- [x] Restrict PreferenceCore to safe personalization (off-on boundary guarded).
- [x] Verify real local activity/audit observability.
- [x] Improve failure isolation and obvious performance issues without destabilizing voice/UI.
- [x] Ensure Settings exposes only real subsystem status/controls.
- [x] Verify TTS profile architecture without claiming unavailable voices.
- [x] Defer Android work until Windows V1 is stable.
- [x] Update end-user/project documentation to match verified behavior.
- [x] Run focused tests and ./run_tests.ps1 before any V1-complete claim (300/300 + 16/16 PASS).

## Files Changed

Tracked modifications in working tree:
- sher/agent/controller.py — session search query context, no-tool working memory recording, candidate clearing on disable, enabled guard on candidate capture.
- sher/brain/deterministic.py — search follow-up regex & engine resolution, natural memory commands (remember, recall, delete).
- sher/brain/providers.py — plumbed last_search_query into HybridPlanner.
- sher/memory/store.py — memory capability aliasing (memory.read/write and private_memory/private_memory_write).
- sher/security/policy.py — memory capability aliasing for trusted role.
- sher/tools/browser.py — query and engine evidence data preservation for session context.
- sher/ui/web_orb_widget.py — WebEngine page detachment and deletion before profile release.
- sher/voice/runtime.py — fail-safe exception guarding for _authenticate_speaker() and FileVoiceGuardVerifier.authenticate().
- 	ests/test_agent_integration.py — Scenario C search follow-up and working memory tests.
- 	ests/test_preferences.py — PreferenceCore candidate off-on boundary regression test.
- 	ests/test_security.py — FINANCIAL_OR_SECURITY matrix and trusted memory capability tests.
- 	ests/test_wake_word_runtime_binding.py — VoiceGuard verifier exception fail-safe regression tests.

Untracked user files (preserved):
- sher/ui/home_robot_widget.py
- 	ests/test_home_robot_widget.py
- progress.md

## Tests Run

- ./.venv/Scripts/python.exe -B -m compileall -q asher tests main.py — PASS (exit 0).
- ./.venv/Scripts/python.exe -B -m unittest tests.test_wake_word_runtime_binding — PASS, 24 tests.
- ./.venv/Scripts/python.exe -B -m unittest tests.test_agent_integration tests.test_preferences — PASS, 17 tests.
- ./.venv/Scripts/python.exe -B -m unittest tests.test_security — PASS, 9 tests.
- ./.venv/Scripts/python.exe -B -m unittest tests.test_ui_adapter tests.test_home_robot_widget — PASS, 24 tests.
- powershell -ExecutionPolicy Bypass -File .\run_tests.ps1 — PASS: syntax/import checks; 300 unittests in 94.54s; legacy voice accuracy smoke 16/16 in 0.8s; exit code 0.

## Tests Still Required

- Live microphone audio and physical display acceptance on target device with enrolled human speaker.

## Known Failures / Resolved

- **[RESOLVED]** VoiceGuard verifier exceptions terminating runtime loop: guarded with fail-safe degradation to guest session in _authenticate_speaker() and FileVoiceGuardVerifier.authenticate().
- **[RESOLVED]** Scenario C search follow-up defect: resolved via last_search_query continuation context and deterministic query resolution.
- **[RESOLVED]** PreferenceCore off-to-on boundary: candidate capture now checks preference_learning_enabled and clears on disable.
- **[RESOLVED]** WebEngine custom profile release warning: page is explicitly detached and deleted before profile release on widget shutdown.
- **[RESOLVED]** Memory capability mismatch: store.py and policy.py now support interchangeable aliases between private_memory* and memory.read/write.

## Important Architecture Decisions

- Current source and current tests outrank historical documentation.
- Core operation remains local-first; no mandatory cloud dependency.
- Wake activation is separate from speaker identity, and identity is separate from deterministic authorization.
- Planner/LLM output never receives unrestricted shell execution or decides its own authorization.
- Consequential actions require deterministic confirmation/authentication and truthful observed results.
- Retries remain strictly bounded and limited to idempotent operations.
- Permanent memory is selective, local, identity-aware, editable, deletable, and exportable.
- Companion orb visual design, geometry, shader, and states remain locked.
