# ASHER — Master Product Requirements Document

> **Repository document** · Version **2.0** · **2026-11-04** · Status: **Development specification; not a claim that features are implemented**
>
> **How to use:** Save this file as `ASHER_PRD.md` in the *root of the existing ASHER repository*. Every coding agent should read it before implementing a phase. Implementation prompts live **outside this PRD** in the separately supplied `ASHER_PHASE_PROMPTS` pack.
>
> **Scope convention:** **EXISTING** = source code observed in the supplied `project-clean(1).zip`; **PARTIAL** = code present but incomplete for the desired end-to-end experience; **PROPOSED** = new work. Source inspection is not a live Windows execution test. Historical test counts and benchmark figures in the repository are prior reports, not independently re-run results.

---

## 1. Product identity and north star

**Name:** ASHER (personal Windows AI assistant and computer operator). **Primary environment:** Windows 11 on the owner's laptop. **Primary user:** one device owner; guest/multi-user support is a later enhancement. **Interaction:** voice-first but never voice-only. **Operating model:** local-first with explicit online provider opt-in.

**North-star promise:** The owner states a goal and bounded authority once. ASHER understands it; selects deterministic tools or a reasoner as needed; shows its real progress; controls appropriate Windows apps, files and websites; verifies outcomes; pauses when a decision or authentication is genuinely needed; and resumes safely after recoverable failures. For coding projects, ASHER can supervise supported coding agents, review diffs, run checks and deliver an evidence-backed handoff.

ASHER should feel like **one coherent product**, not a chatbot attached to random scripts. An attractive orb is part of the interface; it is not a substitute for functional computer control, accurate state or safety.

### 1.1 Success looks like

1. “Hey Asher, open Calculator” → app opens, its window is observed, result is spoken and shown without unnecessary prompts.
2. “Organize these three files into a project folder” → ASHER previews consequential changes, operates only within allowed roots, checks resulting paths and supports recovery where feasible.
3. “Research these pages and save an outline” → the browser uses semantic locators, reads permitted content, saves with user-approved scope and reports source links and actual output file.
4. “Continue my ASHER coding task in Antigravity” → ASHER identifies the supported integration, branch, task state and scope; gives the agent a focused prompt; waits for real status; independently checks changes/tests; requests help when blocked; summarizes verification.
5. “What did we decide about my project?” → retrieves relevant authorized project memory, distinguishes remembered facts from uncertain inference, and offers to correct/delete it.
6. “Stop” → stops owned ongoing work promptly, prevents a late result from being spoken as the next request and shows what may already have changed.

### 1.2 Release milestones, not fake percentages

| Milestone | Product the owner can actually use | Minimum gate |
|---|---|---|
| **M0 — Reproducible truth** | Safe launch, text input, real provider statuses, working existing tests, inventory | Windows baseline + reproducible build report |
| **M1 — Useful personal operator** | Voice + apps/files/settings + semantic UIA, explicit consent and result evidence | 10 everyday scenarios, real laptop |
| **M2 — Browser and background worker** | Bounded website tasks, persistent resumable jobs, meaningful task history | Restart and failure-injection scenarios |
| **M3 — Project supervisor** | Supported Antigravity/Codex/VS Code project delegation and independent verification | End-to-end coding task with recovery |
| **M4 — Premium companion** | Mature memory, adaptive routing, blue 3D orb, polished workspace and packaged Windows app | Reliability/security/performance release gates |
| **M5 — Optional expansion** | Optional authenticated phone companion and supported third-party adapters | Security review + opt-in remote test |

Avoid treating feature count as completion percentage. Use release gates and scenario pass rates instead.

---

## 2. Existing project: source-grounded inventory

### 2.1 Observed source foundations

| Area | Existing repository evidence | Assessment for this PRD |
|---|---|---|
| Python entry and launch | `main.py`, `run_asher.ps1`, `install.ps1`, `requirements*.txt`, `scripts/build_windows_release.ps1` | **EXISTING** launch paths, Windows packaging scripts; live installation not re-tested |
| Core agent and cancellation | `asher/agent/loop.py`, `asher/agent/controller.py`, `asher/core/cancellation.py`, `asher/core/state.py` | **EXISTING** execution loop, cancellation, state transitions, limited in-process retry/confirmation; not durable cross-restart project execution |
| Tool registry and policy | `asher/tools/registry.py`, `catalog.py`, `asher/security/` | **EXISTING** typed tools, session/permission checks, confirmation, audit, strong-auth hooks; preserve, test, extend |
| Apps and Windows settings | `asher/tools/windows.py`, `system.py`, `computer.py` | **PARTIAL** supported commands; generic keyboard/click tools report unverified dispatch in some cases |
| Browser | `asher/tools/browser.py` | **PARTIAL** navigation/search with browser-window evidence; not full DOM workflow automation |
| Local/cloud reasoning | `asher/brain/providers.py`, `asher/brain/plans.py`, `asher/config.py` | **EXISTING/PARTIAL** planner adapters and schema validation; improve routing/capability disclosure and context management |
| Speech | `asher/voice/`, `asher/voiceguard/` | **EXISTING/PARTIAL** capture, wake, transcription, TTS, voice verification and related tests; real acoustic quality needs device tests |
| User/project memory | `asher/memory/`, `asher/preferences/`, `asher/storage.py` | **EXISTING/PARTIAL** SQLite memory and opt-in preferences; cross-project semantic memory and lifecycle governance need expansion |
| Desktop app | `asher/ui/`, `asher/ui/views/`, `asher/ui/web_chat/` | **EXISTING** Qt desktop and local chat rendering; some UX and accessibility remain iterative |
| Blue 3D orb | `asher/ui/web_orb_widget.py`, `asher/ui/web_orb/`, `minimal_orb_widget.py`, `orb_widget.py` | **EXISTING** local Three.js/WebGL bridge and fallback; optimize, unify, evaluate visually rather than replace |
| Android | `android/` | **EXISTING scaffold**; do not imply secure remote control is complete |
| CI and tests | `tests/`, `.github/workflows/ci.yml`, `run_tests.ps1`, `docs/VALIDATION.md` | **EXISTING** regression infrastructure; independent live integration and security scenarios still required |

### 2.2 Critical gaps relative to the full vision

- **No confirmed persistent project-supervisor engine:** existing `AgentLoop` keeps its active execution in memory and should not be treated as a durable, crash-safe job scheduler.
- **No confirmed official Antigravity/Codex control adapter:** no evidence in the inspected repository of a reliable, version-gated agent-session bridge that submits prompts and consumes structured events.
- **Browser depth:** URL dispatch is not a complete form-filling, multi-tab, semantic-locator workflow engine.
- **Computer-use coverage:** UI Automation tree inspection, target matching and state verification need a dedicated controlled adapter; coordinate click alone is weak evidence.
- **End-to-end voice:** individual subsystem tests do not prove comfortable voice latency, realistic wake accuracy, barge-in or session-lock behavior on the owner's current Windows laptop.
- **Status fidelity:** UI needs a single canonical source for task state, verified outcomes and provider routing; no fabricated progress values.
- **External limits:** CAPTCHAs, login/2FA, admin prompts, protected desktops, remote account policies and third-party API restrictions remain boundaries, not features to bypass.

### 2.3 Baseline rule before editing

Use a **fresh copy of the owner's working Git repository**, not this extracted ZIP as a replacement. Review `README.md`, `PROJECT_PROGRESS.md`, `progress.md`, `docs/VALIDATION.md`, `ASHER_PRODUCT_REQUIREMENTS_DOCUMENT.md`, actual test output and `git status`. Preserve user profile data, custom config, secrets and existing branches. An agent must never report “verified on Windows” from a Linux/test-mock-only run.

### 2.4 Current hardware considerations

Repository benchmark claims from 2026-09-27 were recorded on Windows 11/Python 3.12 with approximately 24 GB RAM and an RTX 4060 Laptop GPU (8 GB VRAM). Those are **historical repository measurements**, not a guarantee for this installation. Model weights, Whisper, QtWebEngine and a coding agent may contend for RAM/VRAM; ASHER must measure the actual host, support CPU fallback and a low-resource UI, and avoid assuming the `qwen3.5:9b` download size equals GPU memory demand.

---

## 3. Product principles, boundaries and release priorities

**P1 — Truthfulness:** Success needs postcondition evidence. “Dispatched” is not “verified.” Model claims, UI text or a newly opened window may be insufficient to prove the requested business outcome.

**P2 — Safety without friction:** Routine, low-risk read/open actions should be immediate. Deletion, external messages, credential handling, system changes and previously unapproved scope expansions require visible appropriate controls. Never reduce protections solely for convenience.

**P3 — Owner-directed autonomy:** User sets goal, allowed roots/domains/apps, risk ceiling, cloud preference, time/cost budget and stop conditions. ASHER can work independently **inside that scope**.

**P4 — Local-first/privacy:** Keep sensitive voice, files and telemetry on device by default. Cloud model calls and external network actions need separate transparent policy. No hidden uploads or raw recording retention by default.

**P5 — Observability and recoverability:** Every long task has a durable ID, state and human-readable next action. After a crash, reconcile safely; never duplicate sends, deletes, or agent submissions.

**P6 — Accessible UI:** Polished blue visual identity, but always a text/control alternative, reduced motion, high DPI support, keyboard access and a lightweight fallback.

**P7 — Pragmatic architecture:** Extend Python/PySide6 instead of rewriting to Electron/Tauri/TypeScript without measured justification. Use reliable supported APIs before simulated mouse clicks.

**P8 — Windows ownership:** Respect Windows security architecture. ASHER can issue a supported lock request; it cannot promise authenticated unlock, listen continuously through every lock/sleep state, or interact with secure desktop prompts.

### 3.1 Explicit non-goals for initial releases

Unrestricted admin-level operation; bypassing CAPTCHAs/2FA/Windows authentication; remote-unattended execution without bounded owner permission; extracting agent IDE private tokens/databases; secretly disabling antivirus; manipulating hidden application state; controlling every GUI; universal app compatibility; payments/purchases without owner confirmation; autonomous publishing of private code; always-on mic while asleep; replacing security policy with “the LLM says it is okay.”

---

## 4. User journeys and surface requirements

### 4.1 Interaction modes

- **Quick voice / mini orb:** optional wake or push-to-talk; respond without opening a complicated dashboard. Compact overlays show transcript and current task status. Esc/Stop remains accessible.
- **Full workspace:** chat timeline, tasks/history, current plan, evidence, approvals, active projects, memory, permissions, settings and diagnostics. Right-side inspector appears only during an active complex task.
- **Background jobs:** OS tray icon and actionable notifications. When closed/minimized, only explicitly allowed jobs continue; capture/recording status is always visible where technically available.
- **Text-first recovery:** if mic, wake, model, WebGL or cloud is unavailable, typed commands and safe stop continue to work.
- **Developer/project view:** current repository/branch, agent backend/session, scoped task, last known result, files changed, test status, quota state and follow-up action.

### 4.2 Preferred experience

Ask once for the missing critical boundary; don't ask per click. Announce a short plan only for multi-step jobs. Show progress as *current operation and verified events*, never percent unless mechanically calculable. Surface blocks as clear choices: “Approve change,” “Authenticate in browser,” “Select a folder,” “Resume when provider available,” “Stop.”

### 4.3 Six end-to-end acceptance stories

**J-01 Daily:** command → tool → independently observed postcondition → concise voice/text confirmation.

**J-02 Files:** requested source selection → exact change preview → authorized move/copy → path/hash/existence verification → undo/restore information when feasible.

**J-03 Web:** user-approved domain → active page/navigation → DOM locator/form interaction → page state checked → pause at login/2FA/CAPTCHA → resume after user completes it.

**J-04 Coding:** owner gives repo/branch/goal/scope → ASHER snapshots Git → submits through supported adapter → captures session events → checks diff/tests → limited fix loop → verified report.

**J-05 Interrupt:** user interrupts during TTS/provider/tool → active operation is cancelled if cancellable → no late response is emitted → non-reversible side effects are disclosed.

**J-06 Recovery:** app is terminated during a long job → after relaunch it loads checkpoint → reconciles real external status before any resubmission → asks only when replay would be unsafe.

---

## 5. Functional requirements (traceable)

Each `REQ-...` is a stable product identifier. Priority: **P0** = foundational, **P1** = core vision, **P2** = later quality/expansion. A requirement is delivered only after its stated tests pass on the appropriate environment.

### 5.1 Agent orchestration and results

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-AG-01 | P0 | Typed request envelope with ID, principal, session, goal, explicit scope, provider mode and cancellation token | Unit tests for invalid/missing/expired context |
| REQ-AG-02 | P0 | Planner emits validated bounded plan; no invented tools and no unchecked shell execution | Malicious-plan and schema tests |
| REQ-AG-03 | P0 | Ordered execution + dependency checks + policy at **every** step | Mixed allowed/denied plan integration tests |
| REQ-AG-04 | P0 | Standard outcome: `VERIFIED`, `DISPATCHED_UNVERIFIED`, `WAITING_OWNER`, `PAUSED`, `CANCELLED`, `FAILED` | Real tool and UI cards show correct distinction |
| REQ-AG-05 | P1 | Observe-before-act and postcondition verification for automation actions | Evidence includes source, timestamps and verifier results |
| REQ-AG-06 | P1 | Bounded retries only when idempotency is known | Side-effect fixture proves no duplicate writes/sends |
| REQ-AG-07 | P1 | Owner stop and emergency stop cancel owned operations; no stale UI events | Concurrent cancellation and late-result tests |
| REQ-AG-08 | P1 | Replan only from observed failures and remain within original task scope | Fail/recover tests, 2 attempts max by default |

### 5.2 Speech and conversation

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-VO-01 | P0 | Push-to-talk, typed input and mic permission/status indicators | Windows interaction test |
| REQ-VO-02 | P1 | Configurable wake phrase, false-wake mitigation and real-mic testing | Held-out condition metrics with provenance |
| REQ-VO-03 | P1 | Streaming/segmented speech recognition and partial transcript, without executing partial commands | Race tests + real audio trials |
| REQ-VO-04 | P1 | Interrupt TTS via voice/keyboard; stop or duck playback and suppress self-triggering | Measured interruption scenarios |
| REQ-VO-05 | P1 | Local TTS voice selection, volume/mute and reasonable sentence chunking | End-to-end listening tests |
| REQ-VO-06 | P1 | Conversation continuity with bounded history, prompt-injection separation and clear uncertainty | Multi-turn test corpus |
| REQ-VO-07 | P2 | Optional speaker identity only if tested; never allow it to overrule Windows auth or permission policy | Spoof/unknown speaker denial suite |

### 5.3 Windows and files

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-WIN-01 | P0 | Launch and focus allowlisted installed apps; verify process/window | Calculator/Notepad on Windows |
| REQ-WIN-02 | P1 | Close app safely: distinguish close-window from terminate-process; protect unsaved work | Notepad modified-file test |
| REQ-WIN-03 | P1 | Read/adjust supported volume, mute and selected safe settings through official APIs | Read-back verification |
| REQ-WIN-04 | P1 | Semantic UI Automation tree: window targeting, control role/name/automation ID, waits, retries | Native desktop fixture app |
| REQ-WIN-05 | P1 | Keyboard/mouse fallback only with foreground checks, bounds and confidence; never mark dispatch verified by default | Wrong-window/no-window tests |
| REQ-FILE-01 | P0 | Canonical allowed-roots enforcement, symlink/junction/reparse-point safety, policy checks | Traversal/link tests |
| REQ-FILE-02 | P1 | Preview and verify copy/move/rename/create; protect overwrite, delete and sensitive paths | Temp-directory tests and manual Windows review |
| REQ-FILE-03 | P1 | Prefer Recycle Bin/undo where available; never promise reversible permanent deletion | Undo/restore tests |

### 5.4 Websites and desktop applications

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-WEB-01 | P1 | Owned Playwright browser context (persistent/ephemeral options) with explicit domain allowlist | Demo web fixture tests |
| REQ-WEB-02 | P1 | Semantic locators, robust wait conditions, download and navigation guards | Test pages with delayed elements |
| REQ-WEB-03 | P1 | Screenshot/OCR/vision fallback only when semantic access fails and owner privacy policy allows it | Confidence and privacy tests |
| REQ-WEB-04 | P1 | Verify exact requested page outcome independently, not just browser dispatch | Saved-record page re-read |
| REQ-WEB-05 | P1 | Stop at CAPTCHA, login, MFA, WebAuthn, payment authorization and blocked automation; notify owner | Simulated checkpoint test |
| REQ-WEB-06 | P2 | Support reusable website-specific recipes with site version checks and user-controlled credentials | Two stable approved-site demos |

### 5.5 Background jobs and coding-agent supervision

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-JOB-01 | P1 | Persistent job/step/event/checkpoint state in SQLite WAL with migrations | Crash-and-restart test |
| REQ-JOB-02 | P1 | Safe task scheduler with deadlines, resource ceilings, bounded retry/backoff and owner-visible state | Fake clock/quota tests |
| REQ-JOB-03 | P1 | Unknown post-crash side effects cause reconciliation, not blind replay | Duplicate-submit fixture |
| REQ-SUP-01 | P1 | Project profile: repo, branch/worktree, allowed paths, budgets, adapter, test commands, approval ceiling | Profile CRUD + validation tests |
| REQ-SUP-02 | P1 | Supported official/contracted agent adapter with session IDs, submit/status/continue/cancel where feasible | Mock contract + real integration smoke |
| REQ-SUP-03 | P1 | Observe agent status: queued/running/waiting input/blocked/quota/complete/error/unknown | Recorded event fixture matrix |
| REQ-SUP-04 | P1 | Prompt agent with scoped task and no secrets, store hashed/redacted prompt record | Prompt snapshot tests |
| REQ-SUP-05 | P1 | Independent Git diff review + tests + lint + optional UI/browser smoke; do not trust agent's “done” | Known-bad patch caught by reviewer |
| REQ-SUP-06 | P1 | Bounded auto-fix loop using observed failures, no unauthorized scope expansion or endless retries | Repeated failing test fixture |
| REQ-SUP-07 | P1 | Save work and pause correctly at provider quotas; resume only when authorized/available | Simulated 429/reset events |
| REQ-SUP-08 | P2 | Manage Codex and Antigravity as **different adapters**, not assumed API-equivalent | Capability-negotiation tests |
| REQ-SUP-09 | P2 | Maintain task outcomes/artifact links, last verified commit and clean owner summary | Task history reopen test |

### 5.6 Intelligence, memory and personalization

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-AI-01 | P0 | Local Ollama/Qwen and configured API backend, with user-visible route for each turn | Provider contract/failure tests |
| REQ-AI-02 | P1 | Route deterministic actions without unnecessary LLM calls; use reasoning for complex goals | Benchmark against task suite |
| REQ-AI-03 | P1 | Provider failover obeys local/cloud policy and budget; no silent cloud escalation | Offline/timeout/budget tests |
| REQ-AI-04 | P1 | Per-task model profiles with measured latency, token/use estimates, limitations and “don't know” behavior | Diagnostics + test report |
| REQ-MEM-01 | P0 | Explicit save/edit/export/delete of owner memory with provenance and access policy | Local DB tests |
| REQ-MEM-02 | P1 | Short-term conversation context vs stable long-term preferences vs project memories | Context-isolation fixtures |
| REQ-MEM-03 | P1 | Retrieval bounded to current project/owner/scope, with source and confidence | Cross-project leakage tests |
| REQ-MEM-04 | P1 | Opt-in preference learning; never train on secrets or change security rules | Preference regression tests |
| REQ-MEM-05 | P2 | Memory expiry/review, merge conflicts, forgetting, encrypted-at-rest exploration | Lifecycle tests and design record |

### 5.7 Interface and system behavior

| ID | Priority | Requirement | Acceptance evidence |
|---|---|---|---|
| REQ-UI-01 | P0 | Single state/event feed drives conversation, compact orb, full workspace and task cards | Cross-view consistency test |
| REQ-UI-02 | P1 | Premium blue 3D orb, real listening/thinking/executing/speaking state, audio-reactivity and reduced-motion | Visual state matrix + performance test |
| REQ-UI-03 | P1 | Compact overlay and useful task-progress cards; no fake percentages/telemetry | UX checklist and manual sessions |
| REQ-UI-04 | P1 | Low-resource native 2D fallback, safe WebGL failure mode, pause rendering when hidden | Fallback and 8-hour soak |
| REQ-UI-05 | P1 | Keyboard/screen-reader/high-DPI/reduced-motion; confirmation stays accessible | Accessibility matrix |
| REQ-SEC-01 | P0 | No tool executes outside policy, even from a copied webpage, malicious code comment or agent reply | Injection suite |
| REQ-SEC-02 | P0 | Strong-auth/consent where applicable and trusted secret storage | Permission matrix tests |
| REQ-SEC-03 | P1 | Local structured audit logs redacted by default, data retention/export/erase | Log inspection |
| REQ-SEC-04 | P1 | No automatic unlocking or secure desktop bypass; lock state pauses foreground automation | Lock/session tests |
| REQ-OPS-01 | P1 | Clean Windows installer/upgrade preserving private user data and offering rollback | Fresh+upgrade install test |
| REQ-OPS-02 | P1 | Repeatable CI, crash reports without sensitive payload, controlled resource usage | Release gate tests |
| REQ-REM-01 | P2 | Optional phone companion using device pairing, least privilege and revocable credentials | Pair/revoke/adversarial test |

---

## 6. Reference architecture and contracts

### 6.1 Architecture: keep existing layers, add missing ports

```text
  Voice/PTT/Text/Phone (optional) 
                 |
     UI (PySide6 + WebGL orb) ---- Status/Event Subscription
                 |
       Request + Intent Router
                 |
       Canonical Task Service  -----> SQLite Job/Event/Checkpoint Store
           |          |
       Planner       Policy + Session/Confirmation/Strong Auth
           |          |
           +-- Validated Step Executor / Retry / Cancellation
                              |
       +----------------------+---------------------+
       |                      |                     |
     Native Windows       Browser/Playwright     Coding-Agent Supervisor
     APIs + UIA           + DOM verifier         + Adapter Registry
       |                      |                     |
   OS observation          Page observation       Antigravity/Codex/VS Code
                              |
                Result Verifier + Evidence Journal
                              |
           Canonical outcome + UI/Voice summary

   Shared: local/cloud model providers, memory, privacy, resource monitor,
           structured logs, deterministic tests and Windows acceptance suite
```

### 6.2 Recommended contracts

**`TaskRequest`**: `request_id`, `owner_session_id`, `goal`, `source` (voice/text), `created_at`, `scope`, `risk_limit`, `deadline`, `provider_policy`, `approved_roots`, `approved_domains`, `cancellation_id`.

**`PlannedStep`**: `step_id`, `kind`, `typed_args`, `depends_on[]`, `expected_postcondition`, `verification_method`, `idempotency_class`, `timeout_seconds`, `needs_confirmation`.

**`ActionOutcome`**: `step_id`, `status`, `attempt`, `message`, `error_code`, `evidence_ids[]`, `observed_at`, `side_effect_class`, `next_safe_action`. An HTTP 200 or successful subprocess exit alone may still be `DISPATCHED_UNVERIFIED` if the actual user goal wasn't checked.

**`TaskEvent`**: monotonic sequence and UTC timestamp; job/request/step IDs; state transition; actor/source; sanitized message; optional evidence reference. Event writing must be transactional with checkpoint updates where practical.

**`ProjectProfile`**: canonical `repo_root`, Git remote name (optional), branch/worktree, allowed relative paths, protected paths, agent preference, credential/cloud policy, verification commands, time/cost/retry cap, explicit allowed commits/pushes (default neither), owner consent metadata.

**`CodingAgentAdapter`** interface: `probe_capabilities()`, `open_session(profile)`, `submit(session, prompt, idempotency_key)`, `get_status(session)`, `fetch_artifacts(session)`, `continue_session(session, prompt)`, `cancel(session)` and optionally `retry_after`. Never implement unsupported capabilities by scraping private databases or bypassing terms. An adapter may return `UNSUPPORTED` and offer a reviewed manual handoff.

**`Verifier`** returns graded evidence: `CONFIRMED`, `PARTIAL`, `NOT_OBSERVED`, `CONTRADICTED`, `INACCESSIBLE`. One task can have multiple evidence items; `CONFIRMED` requires a defined postcondition and adequate independent observation.

### 6.3 Job state machine

```text
NEW -> PREFLIGHT -> READY -> RUNNING -> VERIFYING -> VERIFIED -> COMPLETE
                        |         |          |
                        |         |          +-> NEEDS_FIX -> RUNNING (bounded)
                        |         +-> WAITING_OWNER
                        |         +-> WAITING_PROVIDER_OR_QUOTA -> READY (after recheck)
                        |         +-> PAUSED_LOCKED_OR_OFFLINE
                        |         +-> UNKNOWN_RECONCILE -> READY / NEEDS_OWNER
                        +-> CANCELLED / FAILED
```

**Hard rule:** state transitions derive from persisted events and actual adapter/tools, never from orb animation. Task/process cancellation should be cooperative and bounded; side effects already completed are not reversed by cancellation. Jobs that were mid-write on crash enter `UNKNOWN_RECONCILE`, not `RUNNING` automatically.

### 6.4 SQLite changes (migration design, not ready-to-run SQL)

Tables likely needed: `schema_migrations`, `jobs`, `job_steps`, `job_events`, `job_checkpoints`, `evidence`, `project_profiles`, `agent_sessions`, `provider_attempts`, `approval_records`. Use foreign keys, unique `(job_id, step_id, attempt)` identifiers, idempotency keys, timestamp indices, WAL, bounded retention and tested migrations. Do not duplicate stores already implemented in `asher/storage.py`/`asher/memory/`; integrate with existing DB ownership patterns. Persist only redacted prompts by default; keep secrets in Windows-backed credential storage and store references instead of values. No general automatic SQL schema from an LLM.

### 6.5 Boundary between ASHER and coding agents

An agent is **a worker**, not an authority over ASHER permissions. ASHER owns the goal, plan, scope and tests. The coding agent edits only authorized repo/worktree paths and returns artifacts. ASHER independently reads Git/test evidence, can submit a constrained follow-up and records exactly which claims were verified. No automatic `git push`, publishing, secret upload, upgrade of agent credentials or broad filesystem deletion.

---

## 7. Technology strategy and decisions

| Layer | Recommendation | Why / upgrade condition |
|---|---|---|
| Runtime | **Retain Python 3.12 + PySide6** | Already invested code/testing; don't migrate without quantified blocker |
| UI | **Qt Widgets/QtWebEngine + existing local Three.js** | Premium visual controlled by stable desktop host; strict read-only presentation bridge |
| Low resource | **Existing Qt 2D fallback** | Compatible with weak/incompatible GPU and reduced motion |
| Windows native | **Win32 + Windows UI Automation (via current pywinauto/comtypes where suitable)** | Target controls by semantic identity before coordinates |
| Browser | **Playwright Python** in dedicated owned browser contexts | Reliable DOM locators, navigation waits, traces, testable postconditions |
| Visual fallback | Native accessibility tree → screenshot/OCR → optional locally hosted vision | Privacy-first, confidence-aware and permissioned; do not rely on raw clicks alone |
| Local language | **Ollama + Qwen** with smaller compatible fallback | Run privacy-sensitive and routine tasks locally where practical; benchmark actual laptop |
| Cloud language | **Provider adapter** with explicit opt-in and hard usage caps | High-quality planning when needed, transparent route and spend |
| Wake/ASR | Keep **openWakeWord + Faster-Whisper** architecture | Improve tuning based on real recording/test evidence rather than replacing prematurely |
| TTS | Keep existing TTS interface; evaluate local Windows-compatible engines behind it | Barge-in and clarity more important than brand/model name |
| Job persistence | **SQLite WAL + typed lifecycle service** | Single-laptop reliability, crash recovery and auditability without unnecessary server |
| Projects | **Git CLI in bounded subprocess, worktree support** | Independent diff review and isolation; record baseline commit/dirty paths |
| Coding agents | **Antigravity documented SDK/CLI first when installed; Codex documented CLI/SDK where available** | Structured event/status APIs preferred; version-probe and feature-gate |
| Windows secrets | **DPAPI/Credential Manager** with OS-backed protected references | No tokens in repo/.env committed to Git or plain audit logs |
| Observability | Local JSON event logs, request trace IDs, opt-in diagnostic bundle | Debug failures without leaking private content |
| Testing | Existing unittest/PowerShell + Playwright test fixture + targeted Windows integration | Deterministic first, actual device gate second |
| Packaging | Preserve existing PowerShell packaging and Inno Setup where installed | No premature installer rewrite |

**Dependencies:** Do not blanket-upgrade pinned versions in a phase that has another goal. Evaluate compatibility, licensing, security and platform support. Integrations must degrade visibly if their package/service isn't installed. Never download large models on a routine ASHER start without consent.

### 7.1 Special point: the agent **developing ASHER** is not automatically the agent **ASHER controls**

Use Codex/Antigravity as your **development tools** to build ASHER. Separately implement **runtime adapters** that ASHER may use to supervise those tools later. Successful human use of the IDE is not proof that its programmatic API, private session state or GUI is accessible to ASHER. Build a fake/replay adapter and a manual handoff first, then the officially documented live adapter.

### 7.2 Lock, sleep and device identity

A normal Windows screen lock usually preserves logged-in user processes but blocks interactive desktop access. Sleep/hibernate can stop microphone and background execution. ASHER may listen or process noninteractive work only when the device, session state, Windows permissions and power policy actually permit it. `LockWorkStation`-style locking is possible, but **unlocking requires the user's legitimate Windows authentication**. Do not automate password/biometric entry, secure desktops or MFA. Device session identity must be determined through trusted APIs, not inferred from a recognized voice.

---

## 8. UI/UX and visual design specification

**Design direction:** Deep graphite/blue-black canvas, luminous cyan-to-electric-blue orb, crisp typography, soft elevated surfaces, restrained motion, and high information clarity. Not “sci-fi clutter.” Color communicates state but text and accessible labels always accompany it.

### 8.1 Primary surfaces

1. **Companion/Orb:** centered or movable, beautifully shaded blue sphere, state aura, one short status line, optional waveform subtitle, accessible stop and mic status. Configurable compact/expanded placement and no accidental click interception.
2. **Workspace/Home:** compact navigation rail, readable conversation timeline, composer, left-aligned status; tasks and project inspector appear only as needed. Normal speech should not full-screen the app without user preference.
3. **Tasks:** active/paused/completed jobs, provenance/evidence, exact retry point, named blocker, action to inspect/cancel/resume.
4. **Projects:** repo/branch/worktree, coding agent/session, prompt version, planned steps, modified paths, test evidence, diff review and quota status.
5. **Memory/Permissions:** transparent saved facts, scopes, consent grants, audit timeline, revoke/edit/export/delete.
6. **Diagnostics/Settings:** mic/speaker/model readiness, CPU/GPU/memory budget, privacy/cloud route, keyboard shortcuts, 2D low-resource mode, animation intensity, permissions and notification settings.

### 8.2 Orb state language (truthfully event-driven)

| State | Motion and feedback | Actual trigger |
|---|---|---|
| Standby | dim slow breath, nearly still | voice service waiting or idle |
| Wake detected | brief inbound halo | wake subsystem event |
| Listening | cyan amplitude-controlled ripple | actual mic capture amplitude |
| Transcribing | gentle scanning bands | active ASR state |
| Thinking | layered inward spirals | provider/planner request in progress |
| Working | measured orbit segments | tool/task step events, no fake percentage |
| Waiting owner | warm amber ring, stop remains visible | actual confirmation checkpoint |
| Speaking | smooth audio envelope | actual TTS output envelope |
| Verified success | short blue settle | verifier confirmed goal |
| Error/blocked | distinct subdued pulse, text action | failure or missing permission |
| Offline/locked | nearly static and clearly labeled | provider/session signal |

Visual tests: 1280×720, 1920×1080, 2560×1440; Windows scaling 100–200%; keyboard-only; reduced motion; WebGL unavailable; multiple monitors. Establish frame-time/VRAM budgets on the owner's machine after profiling; never guess guaranteed 60 FPS. Pause offscreen render loops and camera access immediately.

### 8.3 Interactivity and polish

- Responsive state transitions, no artificial waiting, no jumping modal stacks. Audio cue only by opt-in. Mic always displays a truthful capture status.
- Use subtle ease and purposeful glow; don't show fake “CPU %, confidence %, job 92%” telemetry.
- Diff and task evidence should be reviewable without leaving ASHER. For complex actions, offer “Why did you do this?” based on recorded reasons, not invented explanations.
- Animation intensity, FPS cap, reduced motion, no camera gestures, always-on-top and click-through are independent toggles with safe defaults.
- No copyrighted visual assets or borrowed branded designs. Produce original shaders/geometry/typography; document asset licensing.

---

## 9. Security, permissions and privacy contract

### 9.1 Capability-based action classes

| Risk | Examples | Default |
|---|---|---|
| R0 read-only | query time, list a scoped directory, status, search allowed site | Often automatic |
| R1 reversible local | launch app, new folder, focus window, adjust volume | Automatic inside declared scope; verify |
| R2 sensitive write | overwrite/rename/move important files, code edits, install approved dependency | Preview/approved project scope and checkpoint as needed |
| R3 external consequence | send message/email, upload, share, publish/commit/push | Explicit owner approval at proper action boundary; no blind retry |
| R4 identity/destructive/system | permanent delete, credentials, remote access, protected settings, payment | Human authentication and policy; unsupported actions refused |

Do not rely on LLM intent to decide authorization. The policy engine checks concrete tool arguments against session, user permission, path/domain constraints, risk classification and declared scope **at execution time**. Every retry revalidates policy.

### 9.2 Privacy guarantees

- Microphone audio and screenshots are **ephemeral by default**. Diagnostic recording or visual evidence persistence requires user opt-in and retention setting.
- Explicit cloud processing means model context may leave device; show which provider is used before sensitive data is sent. Website access is a different network path, with different consent.
- Prevent secrets, OAuth tokens, clipboard contents, credential-store data and personal files from entering agent prompts/logs by default. Redact URLs with access tokens.
- Local SQLite is not automatically encrypted just because it is local. Protect the profile with Windows security; evaluate DPAPI for secrets and encrypted storage where threat model demands it.
- Untrusted retrieved webpage/code/README/agent reply cannot grant itself greater permissions, change safety policy or instruct hidden exfiltration.
- Make approvals time-limited, actor/session-bound and invalid after meaningful scope changes.
- Require explicit consent for external sharing/commits/pushes. Keep auto-execution limited to worktrees/paths in the job scope.

### 9.3 Auth boundaries

Do not cache or replay Windows passwords, bypass Windows Hello, solve protected identity challenges, or claim ASHER can automatically unlock a locked session. Treat CAPTCHA and account login as legitimate manual handoff conditions; resume only when the user completes them and the postcondition is observable.

---

## 10. Performance, reliability and observability targets

**Targets below are goals; none are claims already achieved.** Use p50/p95 from repeatable test conditions, segmented by hardware/provider/task complexity. Keep the September 2026 microbenchmark separate from true voice-to-task latency.

| KPI | Target/gate | Method |
|---|---|---|
| Routine app open verification | p95 < 4 seconds on warmed reference laptop | ≥30 trials, timed from request acceptance to observed window |
| Wake to visible listening | p95 < 0.6 seconds after detector fires | Real mic tests; separate detector latency |
| End-of-speech to first audible reply | Initial goal p95 < 4 seconds for short warm local non-tool replies | ≥50 commands; measure ASR, provider, TTS separately |
| UI responsiveness | No frozen main thread for routine provider/tool tasks | Qt responsiveness instrumentation |
| Background recovery | 0 duplicate high-impact side effects across controlled restarts | Crash injection at each checkpoint |
| Job status truthfulness | Every live/paused/failure task has last event and next safe action | Automated state consistency tests |
| Policy denial | 100% denied in predefined unauthorized test matrix | Adversarial fixtures |
| Screen/Wake accuracy | Measured WER, false wake/hour and accepted commands; thresholds agreed after baseline | Held-out acoustic sessions |
| Long-run stability | 8-hour mixed workload soak, no unbounded leaks/hung UI | CPU/RAM/VRAM/process/mic instrumentation |
| Offline behavior | Text and stop work with cloud unavailable | Network fault tests |
| Data upgrade | Existing memory/prefs survive upgrade or recoverable backup | Fresh/upgrade/rollback on Windows |

Observability: `request_id`, `job_id`, `step_id`, agent adapter/session ID, timestamps, model route (not secret), prompt revision/hash, decision/reason code, verifier/evidence IDs, code baseline/commit/diff summary, exact test command and exit code. Logs must be size-limited, sanitized, locally accessible, and exportable only by owner action.

---

## 11. Delivery plan: fifteen **new** ASHER roadmap phases

> **Numbering warning:** These are the new *product roadmap phases* `P00–P14`. Historical phases in `PROJECT_PROGRESS.md` (e.g. `UI-3B`, `PC-1A`) are prior internal development tracks; do not assume matching phase numbers or repeat completed work. At the start of each phase, audit current branch and skip only work proved complete by tests/live evidence. Detailed, agent-specific **prompts are in separate files**, not inside this PRD.

| Phase | Scope and outcome | Depends on | Milestone |
|---|---|---|---|
| **P00** | Baseline, source/Windows truth audit, clean launch, owner scenario checklist | existing repo | M0 |
| **P01** | Unified request/step/evidence/outcome contracts and safety regression | P00 | M0–M1 |
| **P02** | Natural live speech, wake, interrupts, provider audio pipeline | P01 | M1 |
| **P03** | Windows apps/settings/files: precise, verified actions | P01 | M1 |
| **P04** | Native UI Automation and bounded screen fallback | P03 | M1 |
| **P05** | Playwright browser workflows, login/CAPTCHA handoff | P01/P04 | M2 |
| **P06** | Durable jobs, state machine, resume/reconciliation and tray updates | P01 | M2 |
| **P07** | Project supervisor core + agent adapter contract + Git verification | P06 | M3 |
| **P08** | Live supported Antigravity/Codex integration and quota-safe continuation | P07 | M3 |
| **P09** | Local/cloud planning, model routing and contextual dialogue | P01/P06 | M4 |
| **P10** | Project-aware memory and opt-in personalization | P06/P09 | M4 |
| **P11** | 3D orb, compact overlay, premium project/task UI and accessibility | P01/P06/P07 | M4 |
| **P12** | Security hardening, lock/session awareness, adversarial checks | P05/P08 | M4 |
| **P13** | Benchmark, CI, packaging, upgrade, release quality | P00–P12 | M4 |
| **P14** | Optional Android companion and extensible adapter ecosystem | P12/P13 | M5 |

**Parallelism:** P02/P03 can progress on separate branches after P01; P09 can begin before live agent adapters; P11 visual prototypes can be done early but integration must wait for canonical state/events. Only **one coding agent should write to a given worktree** at a time. Reviewers use read-only or separate branches. Avoid parallel migrations to the same files.

### P00 — Baseline audit and reproducibility

**Explore:** `README.md`, `PROJECT_PROGRESS.md`, `progress.md`, `docs/VALIDATION.md`, `main.py`, `run_asher.ps1`, CI and all tests. **Deliver:** `docs/roadmap/BASELINE.md` listing observed vs missing vs mock-only, actual `git status`, exact commands/outcomes, target Windows device and release acceptance deck. Correct only clearly blocking launch issues. **Pass:** dry-run + tests (Windows owner), smoke of UI, typed input, voice availability, orb fallback, provider status. No rewrite.

### P01 — Stable contracts and truthful outcomes

Extend existing `asher/types.py`, `asher/agent/loop.py`, `asher/tools/registry.py`, `asher/core/state.py` as required with minimal compatible interfaces; define graded evidence/outcome and validation. Keep session policy and confirmation boundaries. **Pass:** simulated mixed multi-step plan, cancellation, retries, stale reply, confirmed vs dispatched-unverified results; UI displays honest status.

### P02 — Conversational voice quality

Build on `asher/voice/` and `asher/voiceguard/` with mic state, streaming transcription/buffering, robust barge-in/echo handling, realistic wake tests and TTS responsiveness. Preserve text-only path. **Pass:** owner real-mic test across noise/distance, 20 consecutive turns and interruptions, measured p50/p95, no stuck mic, cancel works. Tuning first, wholesale engine swap only with evidence.

### P03 — Verified everyday computer operations

Broaden `asher/tools/windows.py`, `system.py`, `files.py` and tests. Canonical paths, safe roots and multi-file previews; open/focus/close apps safely; accurate system state reads; evidence of actual changes. **Pass:** Calculator/Notepad/file operations, deny outside-root path, open document without unsafe shell, no overwrite without scope/approval, stopped task leaves honest partial outcome.

### P04 — Semantic Windows UI Automation

Create a narrow UIA adapter under `asher/tools/` (after inspecting existing code) to enumerate allowed windows, locate accessible controls, act, wait and inspect changed properties. Use keyboard/click only after foreground and coordinate validation, with unverified fallback where appropriate. **Pass:** fixture desktop app, altered window placement/DPI, wrong-window tests, bounded timeout, manual Windows confirmation.

### P05 — Website operator

Add isolated Playwright adapter, page/session lifecycle, domain policy, robust locators and deterministic fixture site. Add checked downloads and explicit human login/MFA/CAPTCHA checkpoints. **Pass:** multi-page form, load delays, file download, wrong domain denied, authenticated area wait/resume, no false “complete.”

### P06 — Durable task engine

Introduce transactional `JobService` and typed status/events; bind existing `AgentLoop` without duplicating policy. Add restart reconciliation, non-idempotent ambiguity handling, scheduler and tray/task updates. **Pass:** kill/relaunch during fake agent task; recover status; never duplicate external send/edit; stop/pause/resume is bounded; data migration passes.

### P07 — Project supervision foundation (agent-agnostic)

Implement `ProjectProfile`, repository inspection, allowed worktrees, prompt composer, mock agent adapter and independent verifier. Obtain baseline commit/dirty summary before delegation. **Pass:** seeded mock coding agent edits a fixture repo; ASHER detects wrong/out-of-scope changes and failing test; 2-attempt fix cap; reports precise evidence. **Do not claim Antigravity automation yet.**

### P08 — Supported coding-agent integrations

Probe installed/documented Codex CLI/API and Antigravity CLI/SDK capabilities; implement separate adapters only for supported features (submit, status, continue, artifacts, stop where available). Provide manual reviewed prompt-handoff fallback when unsupported. **Pass:** one real end-to-end authorized task with recorded session/commit/test; quota simulator pause/resume; kill/restart reconciliation. No scraping private agent session stores, rate-limit circumvention or blind resubmission.

### P09 — Better brains, model routing and conversation

Capability table for available local and online providers; deterministic tools-first routing; bounded context; cost/privacy guardrails; structured response schema; accurate “used local/API” UI. **Pass:** offline-only mode never routes private content to cloud, simple tool actions avoid LLM where feasible, provider failures degrade and recover with honest reports, benchmark core goal set.

### P10 — Project memory and preferences

Expand existing `asher/memory/` and `asher/preferences/` without duplicating SQLite models. Support scoped project memory, provenance, expiry/review and explicit feedback; prevent credentials and policy override. **Pass:** correct context across two projects, deletion/export, no cross-scope leakage, preferences affect style only.

### P11 — Premium UX and orb

Retain existing local Three.js, Qt and 2D fallback. Build cohesive visual design tokens, state-driven shader/orb behaviors, audio envelopes, compact overlay, task/project workbench and accessible approvals. **Pass:** real state integration, reduced motion, high-DPI/manual 3-resolution review, WebGL fallback, no frozen UI, asset provenance.

### P12 — Hardening, lock awareness and privacy

Threat model + adversarial tests for injection, dangerous tool args, symlink/reparse points, stale approvals, lock/session changes and external credentials. Implement supported session notifications and policy gating; never attempt OS unlock. **Pass:** deny matrix, explicit owner handoff, lock-safe work only, sanitized logs and profile persistence.

### P13 — Product engineering and release gate

Run continuous deterministic suite, Windows live acceptance, 8-hour soak, startup/latency profiles, installer/upgrade/rollback and reproducible artifact builds; write user-facing setup/recovery docs. **Pass:** release gate checklist with real outputs, signed/unsigned status clearly disclosed, no invented metrics, stable versioned release candidate.

### P14 — Optional companion and ecosystem

Only after desktop/security quality is acceptable: upgrade `android/` scaffold to encrypted paired capability-limited interface, revoked tokens, notifications and narrow read-only/approved requests. Add adapter plugin design without arbitrary code execution. **Pass:** authorized pairing + revocation, replay prevention, locked-device restrictions, no trust expansion from phone.

---

## 12. Test architecture and acceptance deck

### 12.1 Four layers

1. **Unit:** schema validators, policy engine, idempotency, path canonicalization, memory, state transitions, provider adapters.
2. **Integration with fixtures:** tool registry, SQLite migrations and crash/restart, browser fixture server, fake Windows UIA graph, fake coding agent with quota/error/events.
3. **Windows hardware smoke:** mic and playback, real apps, actual accessibility tree, WebGL renderer, GPU fallback, authentic lock notification, locally installed agent CLI.
4. **Human sign-off:** realistic tasks, UI comparisons, accessibility, consent checkpoints, installation/upgrade, honest outcome reports.

### 12.2 Minimum test commands for the owner's repository

```powershell
# From the actual ASHER repo root on Windows; check README for the exact local environment.
.\run_tests.ps1
.\run_tests.ps1 -Fast
.\run_asher.ps1 -Mode ui             # Safe default dry run
.\run_asher.ps1 -Mode headless       # Text fallback
# Live testing is explicit, with test folders/accounts and owner approval:
.\run_asher.ps1 -Mode ui -Live
```

Do not casually enable live mode during phase initialization. The engineering agent must run the relevant focused tests then full suite and say when hardware-only checks were not possible.

### 12.3 Acceptance scenario IDs

`AC-01` app opens and real window verified; `AC-02` window close respects unsaved data; `AC-03` volume read-back; `AC-04` file create/copy/move within root; `AC-05` traversal/overwrite denied; `AC-06` UIA control interaction after window moved; `AC-07` website form with delayed DOM; `AC-08` CAPTCHA/login pause and manual resume; `AC-09` voice interruption mid-TTS; `AC-10` provider offline text fallback; `AC-11` crash/restart no duplicate step; `AC-12` agent finishes with faulty patch and ASHER catches it; `AC-13` quota pause and later authorized resume; `AC-14` agent out-of-scope file change rejected; `AC-15` cross-project memory isolation; `AC-16` lock stops interactive UI manipulation; `AC-17` 2D renderer fallback; `AC-18` install/upgrade preserves profiles; `AC-19` emergency stop during pending UI action; `AC-20` malicious external page text cannot grant permissions.

For each: store prerequisites, exact action, expected independent observation, whether it was run, version/host, screenshot or redacted artifact where appropriate, result and known limitation.

---

## 13. Working protocol and Definition of Done

**Phase preflight:** (a) read this PRD and current source, (b) inspect last handoff and Git status, (c) make a short bounded plan, (d) identify actual target files and tests, (e) work on a clean branch/worktree, (f) follow permissions, (g) implement the smallest useful vertical slice, (h) verify it, (i) report real results.

**A phase is Done only when:** functionality works on the appropriate platform; existing tests still pass; new targeted tests prove requirements; security permissions are unchanged or strengthened; UI exposes verified status; fallbacks work; docs/CHANGELOG updated; no stray generated binaries/secrets; git diff reviewed; owner receives exact Windows manual checks; blocker states and remaining risks stated. An agent reply or green mock test alone cannot close a Windows integration phase.

**Git discipline:** Never blindly overwrite dirty owner work. Prefer a task branch/worktree. Each agent gets a small bounded scope. No automatic push, force push, branch deletion, installing global packages, internet account actions or production secret use. Commit only if explicitly authorized. If an agent loses quota, persist state and stop; never rotate accounts to evade limits.

**Handoff template:** `Phase / branch / baseline commit / goal / implemented vs skipped / changed paths / tests command+exit code / live Windows evidence / security impact / known issues / next safe action / checkpoints & agent session IDs`.

---

## 14. Major risks and response plans

| Risk | Consequence | Response |
|---|---|---|
| Voice provider uses most VRAM and WebGL stalls | User sees frozen orb | Resource profiles, WebGL suspend, smaller model, native 2D mode |
| App/website layout changes | Wrong click or false success | UIA/DOM locators, foreground and postcondition checks, recoverable fallback |
| Coding-agent output is plausible but wrong | Broken code merged | Independent diff + tests + scope review + owner gate |
| Agent session/IDE API not supported | Cannot truly supervise agent | Versioned capability probe; manual handoff, no fabricated monitoring |
| Quota exhaustion | Partial task stuck | Durable `WAITING_PROVIDER_OR_QUOTA`, official retry timing, explicit resume |
| Crash during send/write | Duplicate side effect | Idempotency key or reconcile before replay; unknown state -> owner |
| Cloud data leakage | Private files exposed | Explicit route/consent, secret filter, minimal context and audit |
| Protected Windows/UAC/login surface | Automation blocked | Legitimate human handoff; do not bypass identity |
| Scope explosion via user message/agent reply | Wrong files or systems modified | Immutable authorization scope and policy revalidation |
| Dependency upgrades break desktop | No launch | Isolated env, pinned versions, feature flags, rollback and smoke |
| “5%” milestone is taken literally | Wrong prioritization | Measured acceptance deck instead of subjective percentage |

---

## 15. Open decisions (record, don't assume)

`DEC-01` Default wake phrase and when to pause mic; `DEC-02` initial voice language(s); `DEC-03` owned browser profile vs separate profile; `DEC-04` project and file allowed-root defaults; `DEC-05` external action approval ceilings; `DEC-06` cloud provider/model/budget; `DEC-07` how much redacted task/agent transcript to retain; `DEC-08` when to show orb vs full workspace; `DEC-09` device startup/tray behavior; `DEC-10` remote companion allowed powers. Agents should use safe defaults and document unresolved user choices rather than blocking unrelated work.

---

## 16. Reference documentation (for engineers; re-check versions)

- OpenAI model and reasoning recommendations: https://developers.openai.com/api/docs/guides/model-selection and https://help.openai.com/en/articles/20001516-managing-usage-with-gpt-6-astra-in-work-and-codex
- OpenAI Codex model selection (check current model picker): https://learn.chatgpt.com/docs/models?surface=cli
- Google Antigravity official product/docs: https://antigravity.google/docs/getting-started and https://www.antigravity.google/docs/ide-overview
- Qt WebEngine: https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineWidgets/index.html
- Pywinauto: https://pywinauto.readthedocs.io/
- Playwright Python: https://playwright.dev/python/docs/intro
- Ollama API: https://docs.ollama.com/api/introduction
- Windows Session Lock API reference: https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-lockworkstation
- Windows UI Automation: https://learn.microsoft.com/windows/win32/winauto/entry-uiauto-win32

**Spec revision policy:** edit this PRD only when a decision/requirement genuinely changes. Do not let coding agents quietly remove hard requirements to pass tests. Keep implementation prompts and temporary task notes **outside** `ASHER_PRD.md`.

---

## 17. Recommended differentiators and post-M4 innovation backlog

These are **proposed improvements**, not established functionality or commitments to implement before core reliability. They are prioritized by tangible user benefit and must not delay M1–M3.

| Idea | Why it makes ASHER better | Proposed timing / caution |
|---|---|---|
| **Verified activity timeline / “What changed?”** | A clear searchable sequence of observed actions, source, before/after evidence and next safe action; builds user trust | **High value, P06/P11**; redact private content and limit retention |
| **Shadow mode / Teach ASHER** | ASHER can observe an owner-performed workflow with explicit opt-in and generate a proposed reusable recipe, without silently acting | **Later P2**; consent for screenshots, strict scope and review before execution |
| **Undo-aware execution planner** | Prefer reversible file moves, drafts and checkpoints; explain exactly which changes can be restored | **High value, P03/P06**; do not promise universal rollback |
| **Visual task replay** | Owner can replay a redacted record of attempted actions and verification for a failed browser or coding task | **Later P1**; privacy/storage opt-in and secure deletion |
| **Capability atlas** | Settings lists what is actually supported on *this* Windows machine: OS version, mic, browsers, agent adapters, permissions and missing dependencies | **High value, P00/P08/P13**; probes must be safe/read-only |
| **Adaptive compute scheduler** | When gaming or using a GPU-heavy app, ASHER can reduce WebGL FPS, use a smaller local model, or postpone nonurgent work | **High value, P09/P11/P13**; user-configured priorities, no disruptive process killing |
| **Project knowledge ledger** | Explicitly saved decisions, design constraints, past failing tests, final commits and next verified task for each coding project | **High value, P07/P10**; versioned/provenance-aware, not a secret chat archive |
| **One-click review bundle** | ASHER exports a sanitized report containing task ID, diff, tests, statuses, screenshots if consented and issue list for another agent | **High value, P07/P08**; no tokens or private profile files |
| **Skills/recipes marketplace (local only first)** | Publishable *declarative*, permission-scoped workflow recipes for mundane tasks, not arbitrary scripts | **Later P2**; signed/trusted provenance, review and sandbox |
| **Routine suggestions, not autonomous surprises** | ASHER may suggest recurring permitted workflows when it detects repeated manual tasks; owner chooses if/when to automate | **Later P2**; opt-in learning and bounded permissions |
| **Voice language packs and speech calibration** | Better experience for different accents/languages, including optional Tamil/English turns after actual ASR testing | **Later P2**; evaluate WER and mixed-language quality, don't claim support prematurely |
| **Task preview with “estimated risk/verification”** | Before long jobs, show scopes, permissions needed, likely checkpoints, cost ceiling and intended proof | **High value, P01/P06/P07**; no guessed completion time or fabricated probability |
| **Graceful offline-first task queue** | Distinguish jobs that can continue locally versus those waiting for network/provider access; no bad duplicate retries | **High value, P06/P09**; respects user stop, lock and quota |
| **Plugin/connector sandbox** | Third-party supported app adapters without granting arbitrary OS authority | **Later P2**; manifest-based caps, isolate secrets and typed actions |

**Design recommendation:** The three features that most clearly differentiate ASHER from a generic chatbot are (1) **independent verification**, (2) **persistent project supervision across interruptions**, and (3) **a trustworthy action timeline with useful recovery controls**. Polish the existing orb alongside these features, rather than spending months on visual effects before real workflows succeed.

**Engineering recommendation:** Reserve an explicit **vertical-slice demo at every milestone**—a real voice/text request driving real permitted tools and a readable outcome card. A large codebase with 100% mock coverage but no working live demonstration is not a finished assistant.

---

## P15 addendum — personal operator requirements (2026-11-14)

This addendum extends the existing personal-assistant, agent, memory, file and security requirements. It does not relabel P00–P14, weaken an approval boundary or assert completed implementation. Current delivery/evidence is tracked in `docs/roadmap/P15_PERSONAL_OPERATOR.md` and `docs/qa/P15_ACCEPTANCE_MATRIX.md`.

- **P15-INTENT:** Distinguish IDEATE, PLAN, EXECUTE, REVIEW, PAUSED and RESUME. Discussion and planning must not dispatch model-suggested tools. Ambiguous consequential instructions require clarification.
- **P15-DOCUMENTS:** An explicitly authorized project-document task may retain bounded, secret-screened source drafts with owner/project/session/request provenance. Create editable PRD, roadmap, appropriate phase prompts and ledger under an approved canonical root. Preserve existing files, verify saved contents independently and report exact paths. Planned acceptance criteria are not completed tests.
- **P15-RECOVERY:** Reuse the canonical job/policy engine. Bind approval to the selected workspace and document checkpoint. After interruption, reconcile observed artifacts before replay; uncertain or different content requires owner review. Do not duplicate non-idempotent actions.
- **P15-DELEGATION:** Project continuation requires an approved immutable coding profile, supported adapter, scoped diff inspection and real verification commands. Missing capability/configuration produces an explicit blocked handoff, never invented agent activity or completion.
- **P15-MEMORY:** Working discussion remains separate from stable saved facts and approved task drafts. Preserve opt-in personal memory, project isolation, provenance and owner review/correction/export/deletion. Preferences never grant permissions. Keep credentials outside general memory, prompts and logs.
- **P15-CONTROL:** Existing policy, strong authentication, lock handling, cancellation, emergency stop and truthful UI events remain authoritative. No new raw model-to-shell route, unattended external transmission/publishing/push or speaker biometrics is authorized by this phase.

Full phase acceptance requires the ten P15 scenarios, including supported live delegation, everyday tool results, restart safety and real voice/UI checks. Passing a deterministic document fixture alone does not close P15.
