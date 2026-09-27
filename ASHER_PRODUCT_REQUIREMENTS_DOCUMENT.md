# ASHER — Product Requirements Document

**Document version:** 1.0  
**Date:** 27 September 2026  
**Product:** ASHER for Windows 11  
**Document purpose:** Define a practical product direction and requirements based on the repository’s present implementation.  
**Status:** Proposed requirements for an actively developed project. This document does not certify the current build as production-ready.

## 1. Executive summary

ASHER is a local-first Windows desktop companion for voice and text conversations, user-controlled local memory, and explicitly bounded computer actions. The product should feel fast and calm to use, explain what it is doing, and make an action’s authority and outcome clear. Users should be able to speak through a shared microphone or type in the desktop interface. ASHER should respond with concise speech and text, and it should carry out only actions available through its registered, typed tools and permission policies.

The current code already provides much of the foundation: a desktop application, local web-based chat UI, companion/orb presentation, microphone and speech components, local planner integration, local storage, tool execution, diagnostics, emergency stop, guest/secure modes, and regression tests. The most important gaps are Windows end-to-end validation, measurable microphone startup and interaction timing, reliable wake detection, planner readiness/quality, realistic tool completion verification, VoiceGuard reliability, and final product packaging and supportability.

The product should be delivered in evidence-based stages. “Production ready” means the Windows release gates in this PRD have been met on supported devices; it does not mean every future multimodal feature has been built.

## 2. Product vision

Make ASHER a dependable personal computer companion that is easy to talk to, useful for everyday desktop tasks, respectful of local data, and predictable when it acts. The UI should be restrained and polished, with the chat as the primary surface and the companion scene as an intentional secondary view. Users should not need to understand the model stack to start a conversation or see why an action is waiting for approval.

### Product principles

1. **Useful before theatrical:** speed, clarity, and correct outcomes matter more than animation.
2. **Local by default:** keep speech, memory, and planning on the device where configured; disclose any cloud route.
3. **Bounded execution:** natural-language planning can select only registered tools; it cannot produce arbitrary shell commands for execution.
4. **Authority is explicit:** shared voice access does not imply owner identity or access to private data.
5. **Inspectable outcomes:** show the requested action, its status, and evidence of completion or failure.
6. **Graceful degradation:** text, wake fallback, and native UI fallback remain usable if an optional model or renderer is unavailable.
7. **Honest claims:** experimental accuracy, safety, and performance are labeled as such until measured on representative Windows hardware.

## 3. Goals

- Provide a straightforward desktop chat and voice assistant on Windows 11.
- Reduce perceived and measured delay from Start Listening to ready-to-hear without sacrificing model correctness.
- Make “Hey Asher” activation responsive while keeping false activations acceptably low.
- Make supported everyday actions work through a clear and auditable permission system.
- Let multiple people use shared mode as guests without treating them as the owner.
- Preserve secure-mode fail-closed behavior and require stronger local authorization for sensitive operations.
- Give the user meaningful controls for memory, settings, permissions, voice, appearance, activity, and emergency stop.
- Establish repeatable test and release gates that distinguish mocked tests from real-device validation.

## 4. Non-goals for the initial dependable release

- Arbitrary PowerShell, CMD, Python, or shell execution from natural-language prompts.
- High-risk account, financial, or identity decisions based on voice recognition alone.
- Claiming replay-resistant speaker authentication without a demonstrated, independently reviewed threat evaluation.
- Fully autonomous use of the entire desktop or guaranteed execution of every possible command.
- Real-time screen comprehension, broad object recognition, or trained emotion understanding.
- Gesture control, mobile parity, cloud synchronization, or multiple independently authenticated profiles as release blockers.
- Replacing the existing action, VoiceGuard, wake-model-binding, or memory architecture without evidence that a targeted change is necessary.

## 5. Users and usage contexts

### Primary user: device owner

The owner configures the local models, microphone, voice, memory, trusted applications, and permissions. They can select secure mode and manage owner-only capabilities. They need diagnostics when the microphone, planner, model, or action fails.

### Guest/shared user

A person in the room can speak in shared mode and ask guest-safe questions or request a bounded operation. They are treated as anonymous. Their requests must not access private owner memory or gain owner rights merely because the owner is present or because the system recognizes a voice.

### Secondary user: developer/operator

The developer installs the project, runs tests, reviews logs and diagnostics, updates local model settings, and validates each release on the target Windows device.

## 6. Product scope and present implementation

The table describes the inspected development package. “Present” means the repository contains a feature and automated coverage; it does not imply all real Windows behavior is validated.

| Area | Present in current development package | Product requirement / gap |
|---|---|---|
| Desktop | PySide6 app, local QtWebEngine chat surface, retained native management views | Validate fresh install, upgrades, DPI/scaling, startup, crash recovery, and long sessions on Windows |
| Visual companion | Local Three.js/WebGL orb; male/female supplied anime artwork | Artwork is not a rigged 3D avatar. Rigged avatar is an optional later milestone, not a gate for reliable chat |
| Voice start | Speech model preloads in background and the transcriber is reused | Measure click-to-ready time on supported hardware; surface preparation progress and failures |
| Wake | “Hey Asher” phrase; transcript-only fallback remains | Neural detector is not release-qualified; collect and evaluate mixed-label sessions, calibrate on validation only |
| Speech | Faster-Whisper path and text-to-speech integrations | Verify microphone device selection, recognition quality, playback, barge-in behavior, and recovery on Windows |
| Planning | Deterministic and configurable local/cloud model providers; structured tool requests | Setup and model readiness must be clear; planner must never bypass tool registry or permission checks |
| Actions | Typed tools for selected apps, browser search, clock, volume, screenshots, input, files, memory, and workflows | Define per-tool guest/owner/confirmation policy; validate completion and failure evidence for each action |
| Speaker access | Optional ECAPA-based VoiceGuard with integrity and registry checks; fail-closed behavior | Small-data performance is unproven and live rejection has occurred; keep non-high-risk and optional until validated |
| Memory | Local SQLite-backed memory and session context | Clarify scope, retention, delete/export behavior, guest isolation, and restart persistence |
| Safety | Emergency stop, typed tools, permission/confirmation and activity mechanisms | Validate stop semantics during listening, planning, confirmation, and speech/action execution |
| Testing | Repository reports 333 automated tests and 15 web view checks | Add Windows hardware acceptance and quantified release gates; report mock vs live coverage accurately |

## 7. Core user journeys

### 7.1 First launch and setup

1. User launches ASHER from the supported installer or shortcut.
2. ASHER runs a non-destructive readiness check for Python/runtime components, local model provider, speech model cache, microphone, and writable local data directory.
3. The user sees exactly what is ready, missing, or optional. No multi-gigabyte model downloads begin without a clear size and explicit user action.
4. User selects a conversation model and tests a sample response.
5. User selects a microphone and performs a short level check.
6. ASHER opens the chat surface with text input available even if voice setup is incomplete.

**Acceptance:** first-run setup never silently overwrites user settings or downloads models; it offers a clear recovery path for every blocking error.

### 7.2 Start a voice conversation

1. User clicks Start voice.
2. UI immediately changes to “Preparing” or “Listening”; it must not appear frozen.
3. ASHER reuses already initialized speech resources and opens the selected microphone.
4. ASHER clearly shows microphone state and selected mode.
5. User says “Hey Asher” and speaks a request; ASHER transcribes, responds, and returns to standby.
6. If the microphone or speech model fails, ASHER tells the user and leaves text chat available.

### 7.3 Ask for an everyday supported action

1. User says or types a request such as “What time is it?” or “Open Calculator.”
2. ASHER either answers deterministically or produces a structured request for an available registered tool.
3. The policy layer checks mode, identity context, permissions, risk, and confirmation requirements.
4. If an action requires confirmation, the UI describes the exact operation and offers approve/cancel; otherwise the tool runs.
5. ASHER reports completed, failed, canceled, or uncertain. “Done” is shown only when the tool provides configured evidence of success.

### 7.4 Emergency stop

1. User invokes Emergency Stop from the UI or supported keyboard shortcut.
2. ASHER stops microphone capture and cancels active planning and cancellable tool work, stops speech output, and blocks new actions.
3. The UI visibly shows the stopped state. A separate reset action is required to resume.
4. The event is recorded locally without capturing unnecessary audio.

### 7.5 Shared mode and owner mode

Shared mode treats every speaker as a guest and exposes only the guest-safe tool policy. Secure mode may invoke VoiceGuard to establish a local owner session, but a voice match never independently approves a high-risk operation. If VoiceGuard is unavailable, invalid, or uncertain, the user remains a guest. The user can always select text interaction and can stop the microphone.

## 8. Functional requirements

Priority key: **P0** = release blocker; **P1** = important near-term requirement; **P2** = later enhancement.

### 8.1 Desktop UI and interaction

- **FR-UI-01 (P0):** Home shall present one primary conversation feed and one clear message composer. Navigation and status shall not duplicate the same runtime information in multiple panels.
- **FR-UI-02 (P0):** The UI shall expose voice start/stop, emergency stop/reset, current mode, microphone readiness, model readiness, and pending confirmation state.
- **FR-UI-03 (P0):** Every asynchronous operation shall show a non-blocking status and return control to the user where safe.
- **FR-UI-04 (P0):** Text entry shall remain available when microphone, wake detector, TTS, or companion renderer fails.
- **FR-UI-05 (P0):** Conversation and action-result content shall be rendered safely as text; assistant output must not execute HTML or scripts.
- **FR-UI-06 (P1):** The companion orb shall reflect the actual states: standby, listening, understanding, planning, waiting for confirmation, speaking, error, and stopped. Visual state shall not imply authorization.
- **FR-UI-07 (P1):** Male/female anime companion selection shall persist locally and remain presentation-only. A 3D animated model is optional until licensed/available assets and performance requirements are defined.
- **FR-UI-08 (P1):** UI shall support keyboard navigation, visible focus, readable contrast, text scaling, reduced motion, and usable compact window sizes.
- **FR-UI-09 (P1):** The user shall be able to inspect and clear conversation history and manage local memory from an obvious location.

### 8.2 Voice and wake interaction

- **FR-VOICE-01 (P0):** Start voice shall report distinct states for initializing, ready/listening, permission blocked, no device, and failed setup.
- **FR-VOICE-02 (P0):** Speech resources shall be initialized once where possible and reused across stop/start cycles. Background preload shall not freeze the UI or open the mic unexpectedly.
- **FR-VOICE-03 (P0):** The current “Hey Asher” phrase and fallback behavior shall remain configurable without silently changing the user’s chosen wake phrase.
- **FR-VOICE-04 (P0):** A wake-model artifact shall not be deployed unless registry binding, content fingerprint, dataset fingerprint, preprocessing identity, and runtime compatibility pass.
- **FR-VOICE-05 (P0):** Wake threshold selection shall use validation data only. Final test data shall be held for final evaluation and shall not be repeatedly used for tuning.
- **FR-VOICE-06 (P0):** Voice diagnostics shall expose start-to-ready, wake-to-transcription, transcription, planner, tool, and speech timings with bounded local retention and no raw audio unless separately opted in.
- **FR-VOICE-07 (P1):** User shall be able to interrupt speech output. True full-duplex barge-in, echo handling, and cancellation shall be implemented only after target-device testing.
- **FR-VOICE-08 (P1):** Voice responses and transcripts shall identify when cloud transcription or planning is active.

### 8.3 Conversation and planner

- **FR-AI-01 (P0):** Planner shall receive the minimum context required for the current conversation; private memory shall not be sent to cloud providers unless the user explicitly enables and understands that behavior.
- **FR-AI-02 (P0):** Planner output for actions shall conform to a strict schema and map only to registered tools with validated arguments.
- **FR-AI-03 (P0):** If the planner is unavailable or returns invalid output, ASHER shall provide a clear explanation and may use deterministic supported command handling; it shall not fabricate action completion.
- **FR-AI-04 (P0):** User-visible responses shall distinguish an answer, a planned action, a running action, and a verified result.
- **FR-AI-05 (P1):** Recent same-session context may be used locally. Session boundaries and private-memory boundaries shall be tested and documented.
- **FR-AI-06 (P2):** Conversational style may be configurable (concise, detailed, voice-first) without claiming trained emotion understanding.

### 8.4 Tools and computer actions

- **FR-TOOLS-01 (P0):** All computer actions shall be implemented as typed tools. No general natural-language-to-shell execution shall be exposed.
- **FR-TOOLS-02 (P0):** Each tool shall define its argument schema, required access level, confirmation level, cancellation behavior, timeout, audit event, and completion evidence.
- **FR-TOOLS-03 (P0):** The UI shall show the action name and relevant target before any action requiring confirmation.
- **FR-TOOLS-04 (P0):** Emergency stop shall block new tool execution, invalidate pending confirmations, and cancel active work to the extent supported by the underlying operation.
- **FR-TOOLS-05 (P0):** Shared guest mode shall expose only an explicitly reviewed guest-safe allowlist. Guest status shall never be silently promoted to owner.
- **FR-TOOLS-06 (P0):** File operations shall be scoped, validated, previewed where appropriate, and confirmed according to risk. Deletion shall have a recoverable/trash strategy when supported.
- **FR-TOOLS-07 (P0):** Input automation and screenshots shall remain gated by policy and local confirmation where configured. Tool completion must not be inferred from successful dispatch alone.
- **FR-TOOLS-08 (P1):** Tool registry shall include clear enable/disable controls and diagnostics that state why a tool is unavailable.
- **FR-TOOLS-09 (P1):** Each supported Windows action shall have an automated mock test and a documented real-device acceptance procedure.

### 8.5 Identity, permissions, and safety

- **FR-SAFE-01 (P0):** VoiceGuard shall fail closed to guest access on missing, stale, mismatched, revoked, corrupt, or incompatible model/enrollment/registry state.
- **FR-SAFE-02 (P0):** VoiceGuard match shall not authorize payments, account security, credential entry, or other high-risk operations.
- **FR-SAFE-03 (P0):** Shared mode shall explicitly label that speaker verification is skipped and owner-only memory is unavailable.
- **FR-SAFE-04 (P0):** Confirmation shall bind to the requesting session and exact action arguments. It shall expire and be invalidated by stop or session change.
- **FR-SAFE-05 (P0):** Activity records shall include action intent, access context, confirmation decision, result state, and safe evidence without storing raw audio by default.
- **FR-SAFE-06 (P0):** User shall be able to stop listening and close the application without losing control to a background listener.
- **FR-SAFE-07 (P1):** Security documentation shall identify model limitations, supported threat assumptions, and the difference between speaker similarity and identity proof.

### 8.6 Memory, privacy, and data

- **FR-DATA-01 (P0):** Memory and settings shall be stored locally by default in a documented location.
- **FR-DATA-02 (P0):** User shall be able to view, edit, export, and delete stored memory and conversation history.
- **FR-DATA-03 (P0):** Guest conversations shall not enter owner-private memory without an explicit owner-mediated save action.
- **FR-DATA-04 (P0):** Logs shall minimize sensitive content and provide retention controls.
- **FR-DATA-05 (P1):** Cloud providers shall be disabled unless configured; every outbound data category and provider route shall be documented.

## 9. Non-functional requirements and proposed targets

These targets are **proposed release targets**, not measurements of the current build. They must be evaluated on a documented Windows 11 laptop profile (the intended reference class includes an RTX 4060 Laptop GPU and 24 GB RAM) and at least one CPU-only fallback profile. Record exact microphone, driver, model, quantization, thermal state, and warm/cold cache conditions.

| ID | Requirement / target | Measurement |
|---|---|---|
| NFR-PERF-01 | Warm Start voice click-to-ready: p95 ≤ 1.5 s | 30 repeated starts after app/model warmup; ready means mic capture is open and UI reports ready |
| NFR-PERF-02 | Cold Start voice click-to-ready: p95 ≤ 8 s after all required model files are already present | 10 cold app launches; exclude network/model downloads and report separately |
| NFR-PERF-03 | Wake event to visible “understanding” state: p95 ≤ 500 ms | Timestamped real-mic trials with synchronized event log |
| NFR-PERF-04 | End of utterance to first response audio: target p95 ≤ 3 s for short supported requests on the reference device | At least 50 representative requests, separate ASR, planner, tool and TTS timing |
| NFR-WAKE-01 | Wake recall ≥ 95% on held-out speakers/conditions for the supported model profile | Session-separated and speaker/condition-diverse test set; report confidence intervals |
| NFR-WAKE-02 | False wake ≤ 1 per 8 hours of representative negative audio in the final test set | Long-form negative audio, multiple sessions and conditions; threshold fixed from validation only |
| NFR-QUALITY-01 | ASR word error rate and intent success shall be reported by noise, distance, and microphone | Frozen speech evaluation set; no unsupported “works for everyone” claim |
| NFR-RELIABILITY-01 | 8-hour soak: no uncaught crash, runaway CPU/GPU use, stuck mic, or unrecoverable UI state | Windows soak with event and resource logging |
| NFR-RELIABILITY-02 | On model/provider/audio failure, text UI and safe stop remain usable | Fault injection and Windows acceptance tests |
| NFR-SAFETY-01 | 100% of simulated unauthorized and invalid-tool requests are denied; 100% of high-impact test actions require required confirmation | Permission matrix tests across guest, owner, stopped, expired, and stale-session states |
| NFR-PRIVACY-01 | No raw audio persisted by default; no cloud route without explicit configuration | Filesystem/network inspection and provider-route tests |
| NFR-UI-01 | Core chat usable at 1280×720 and 1920×1080, 100–150% Windows scaling | Visual and keyboard acceptance checks |
| NFR-ACCESS-01 | Core workflows operable by keyboard; state not conveyed by color alone | Manual accessibility review and automated accessibility checks where available |
| NFR-UPDATE-01 | Upgrade preserves user memory/configuration and creates a recoverable backup | Upgrade/rollback acceptance on a copied real installation |

Targets may be revised with evidence and user agreement. Wake and response metrics must be reported separately; one aggregate “accuracy” number is insufficient.

## 10. UX and visual direction

The everyday experience should prioritize a polished, quiet chat workspace similar in restraint to high-quality productivity software: clear typographic hierarchy, neutral surfaces, disciplined spacing, one accent color, and a small number of visible controls. Avoid decorative noise, excessive gradients, fake telemetry, duplicated status cards, and dashboard panels that do not help the current task.

The default Home screen should contain:

- compact product identity and mode indicator;
- chronological conversation with readable timestamps only when useful;
- one composer with text entry, send, and voice control;
- a concise microphone/model state and actionable error details;
- confirmation UI only when required;
- navigation to Memory, Permissions, Activity, Settings, and Diagnostics.

Companion mode may show the existing orb and supplied male/female anime artwork. The orb and any model animation communicate interaction state only; they must not substitute for textual status or permission prompts. A rigged model is a visual enhancement requiring licensed assets, tested rig/viseme animation, reduced-motion support, and GPU performance limits.

## 11. Technical constraints and integration

- Preserve the existing Python controller, typed tool registry, VoiceGuard binding checks, wake-model registry, cancellation paths, audit trail, and native fallback unless a documented issue demands change.
- Main desktop target is Windows 11. Linux/offscreen UI test results are helpful but not substitutes for Windows acceptance.
- Keep the user’s project virtual environment and local data separate from disposable updates. Upgrades must back up configuration and support rollback.
- Keep frontend assets bundled locally; no runtime dependency on remote fonts/CDNs for core UI.
- Treat OpenAI/cloud model providers as optional, user-configured dependencies. The base product must disclose when any content leaves the device.
- Preserve immutable raw voice datasets. New recordings and processed splits use versioned derived directories and manifests.
- Do not ship example, mock, or synthetic checkpoints as validated personal models.

## 12. Roadmap and release gates

### Phase 0 — Release candidate definition and Windows baseline (P0)

- Freeze the supported Windows, Python, GPU/CPU, audio-device, and local-model matrix.
- Run clean install, existing-project upgrade, rollback, and app restart on the target laptop.
- Record baseline voice readiness, short-command latency, CPU/GPU/RAM, and failures.
- Verify the emergency stop and every current supported action on an isolated test account and safe test files.

**Exit gate:** documented repeatable setup and measured baseline; no critical loss of user data; text and stop remain usable when optional services fail.

### Phase 1 — Everyday conversation and tool reliability (P0)

- Confirm Ollama/local provider setup, clear unconfigured state, and sample response check.
- Exercise a fixed command matrix for time, application launch/close, public search, volume, and allowed file operations.
- Add tool-specific completion evidence and unambiguous failure messages.
- Verify guest/owner access matrix and confirmation flow end to end.

**Exit gate:** all P0 safety tests pass; user can complete a defined set of representative voice and typed tasks without misleading “done” responses.

### Phase 2 — Voice latency and wake quality (P0)

- Collect mixed-label recordings in quiet, fan, distance/angle, and target laptop-microphone conditions.
- Preserve raw audio; review clips and version all derivatives.
- Train candidate WakeNet V2 with augmentation and balanced sampling; tune only on training/validation data.
- Measure false wakes over long negative streams and wake recall across held-out sessions.
- Keep transcript fallback until deployment gates pass and rollback is tested.

**Exit gate:** meet the approved wake target and latency target on the actual laptop; demonstrate safe fallback when model binding fails.

### Phase 3 — Speaker access and privacy validation (P1)

- Expand enrollment sessions and evaluate genuine/replay/impostor conditions using documented procedures.
- Diagnose current live rejection before changing thresholds or classifier.
- Test stale, revoked, tampered, missing, and mismatched state; verify guest fallback every time.
- Document exactly what VoiceGuard can and cannot authorize.

**Exit gate:** measured operating characteristics and independent review of intended authorization use. Until this gate, use VoiceGuard only as a convenience signal for low-risk owner features, never high-risk proof.

### Phase 4 — UI and support polish (P1)

- Validate keyboard/focus/accessibility, multiple display scales, long history, animation reduction, GPU fallback, and clear errors.
- Validate visible companion states against actual audio events and ensure no stale/hidden orb state.
- Add support bundle that redacts tokens, private memory, and raw audio by default.

**Exit gate:** Windows UI acceptance checklist passes; no critical UI blocker, inaccessible core control, or false authorization display remains.

### Phase 5 — Optional multimodal expansion (P2)

- Define a separate small gesture-recognition experiment with consent, dataset governance, held-out sessions, and a bounded non-sensitive action.
- Treat screen/OCR perception as opt-in, visible, and narrowly scoped.
- Consider rigged anime companion models only after obtaining appropriate licensed assets and proving animation quality/performance.

**Exit gate:** each feature has an independent privacy review, measurable evaluation, and disabled-by-default behavior until accepted.

## 13. Test strategy

1. **Unit and regression:** model bindings, permissions, session identities, typed arguments, wake preprocessing, cancellation, memory isolation, rendering safety, settings, and migration.
2. **Integration:** local model provider, speech model load/reuse, QtWebChannel, Three.js scene lifecycle, tool confirmation, audit state, and emergency stop.
3. **Windows hardware acceptance:** actual microphone devices, SAPI/TTS, CUDA and CPU fallback, local model availability, graphics driver, DPI scaling, app control, file paths, and Windows credentials where used.
4. **Audio evaluation:** frozen train/validation/test manifests with no session leakage; long continuous negatives; multiple distances/noise levels; precision, recall, false wake/hour, miss rate, calibration, and confidence intervals.
5. **Security/policy:** guest and owner, invalid model, revoked enrollment, stale confirmation, changed arguments, emergency stop races, malformed planner output, unregistered tools, and path traversal.
6. **Usability:** five first-time users complete setup, start a text chat, start/stop listening, run an allowed action, understand a denied action, and find/delete memory. Record errors and completion time.
7. **Release qualification:** signed/known artifact checks, backup and rollback, versioned logs, release notes, and an explicit list of tested hardware/models.

## 14. Success metrics

ASHER is ready for a dependable first public/private release only when:

- P0 functional requirements and Windows release gates pass;
- all documented supported tools have defined policy and completion evidence;
- the voice readiness, utterance response, and wake targets are measured on reference hardware;
- wake-model selection has not used test data and test performance meets approved criteria;
- stop behavior and access-mode boundaries pass dedicated safety tests;
- setup, diagnostics, recovery, backup, and rollback work for a non-developer;
- all unverified claims are labeled accurately in the UI and documentation.

Product usage metrics (opt-in and local by default) may include: successful first-run setup, successful task completion by tool, tool refusal correctness, wake false-positive and miss rate, voice start failure rate, median/p95 response time, crash-free sessions, confirmation cancellation, and user-reported clarity. Raw voice capture is not required for these measures.

## 15. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Wake false activations or missed speech | Poor experience; unintended listening/actions | Keep fallback, tune on validation, evaluate long negative streams, require policy before actions |
| Cold model load feels like a hang | User abandons voice setup | Background preload, explicit states, measured timing, model setup diagnostics, text path available |
| Small speaker data gives misleading confidence | Owner features granted incorrectly | Fail closed; no high-risk auth; expand sessions; report confidence/limits |
| LLM hallucinates an action or result | User trusts an unperformed or wrong action | Typed allowlist, argument checks, verification evidence, truthful state reporting |
| Guest voice reaches owner data | Privacy exposure | Separate guest identity/session/memory scopes, explicit policy matrix, regression tests |
| Windows drivers differ from development tests | Broken mic/TTS/WebGL/action behavior | Real Windows hardware matrix, diagnostics, CPU/native UI fallbacks |
| UI overemphasizes spectacle | Clutter and reduced trust | Chat-first hierarchy, restrained design system, companion scene as optional secondary surface |
| Upgrade damages existing local data | Loss of user work | Backup-before-update, migration tests, rollback instruction, immutable raw data |
| Cloud use is unclear | Unintended disclosure | Off by default, visible provider state, document exactly what is transmitted |

## 16. Open product decisions

These decisions can be resolved during Phase 0 without blocking the present project plan:

- Exact minimum supported Windows 11 build and Python deployment strategy.
- Default local model recommendation and whether a separate model download is acceptable in setup.
- Whether shared mode is enabled by default for fresh installs or requires an explicit first-run choice.
- Final confirmation matrix for screenshot, keyboard/mouse, file, messaging, and app-control tools.
- Whether the anime companion should remain image-based for the first reliable release or use a separately sourced and licensed rigged 3D character.
- Whether the public-facing product name expands ASHER or keeps the current project branding.

## 17. Glossary

- **Wake phrase:** The spoken phrase that activates a voice turn; currently “Hey Asher.”
- **Shared mode:** Microphone use for anyone nearby, with guest-level permissions and no owner identity claim.
- **Secure mode:** Optional session that checks an enrolled speaker using VoiceGuard, with fail-closed degradation.
- **Typed tool:** A named action with validated input, explicit permission policy, and defined result handling.
- **Fail closed:** If identity or policy evidence is invalid or unavailable, access is reduced rather than granted.
- **Wake fallback:** The existing transcript-based phrase detection used when a qualified personalized neural wake detector is unavailable.
- **Production ready:** A release that passes the documented installation, Windows hardware, reliability, privacy, usability, and safety gates; it does not imply all roadmap features are complete.
