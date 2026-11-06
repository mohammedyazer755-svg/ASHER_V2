# Independent review — P06: Durable job service and safe restart

**Verdict: PASS WITH RISKS.**
Review date: 2026-11-06 (Asia/Calcutta).  
Reviewer: Antigravity (Independent Audit Agent).  
Worktree under review: `D:\VOICE AI-P06` on branch `feature/p06-durable-jobs`.  
Baseline commit: `bc2870b5f724c7f36b02c96508194d2c74cda082` (P05).

---

## 1. Reviewed Revision and Git State

- **Branch:** `feature/p06-durable-jobs` (Worktree: `D:\VOICE AI-P06`)
- **Baseline Commit:** `bc2870b` (`feat(p05): Playwright browser operator, domain allowlist, and owner handoff`)
- **Tracked Modified Files (7 files, +215 / -12 lines):**
  - `asher/agent/controller.py` (+51, -1) — Exposes `list_jobs`, `recover_job`, `pause_job`, `cancel_job`; wires `JobStore` into controller lifecycle.
  - `asher/agent/loop.py` (+116, -2) — Journal pre-dispatch (`before_step`) and outcome acknowledgment (`acknowledge`), budget enforcement, deadline timer, safe crash recovery (`recover`), and unreconciled pause gates.
  - `asher/storage.py` (+18, -1) — Bump `SCHEMA_VERSION` to 3, introduce atomic multi-statement migration inside `BEGIN IMMEDIATE`, downgrade refusal for newer schema versions.
  - `asher/ui/companion_adapter.py` (+14, -0) — UI desktop adapter methods for task listing, pausing, resuming, and cancelling.
  - `asher/ui/views/workspace.py` (+5, -2) — Registers `TasksPage` in primary navigation stack and navbar.
  - `tests/test_playwright_browser.py` (+7, -4) — Asserts that generic resume cannot blindly replay paused browser checkpoint steps.
  - `tests/test_ui_consolidation.py` (+4, -2) — Updates navigation bar routing assertions to include `Tasks`.
- **Untracked P06 Files (6 files):**
  - `asher/agent/jobs.py` — Durable SQLite journal tables, transactional constraints, `process_birth` PID-reuse detection, hash binds (`plan_hash`, `spec_hash`), and `JobStore` lifecycle.
  - `asher/ui/views/tasks_view.py` — Desktop Tasks page displaying persisted state, tool names, step progress, and pause/resume/cancel controls.
  - `docs/roadmap/handoffs/P06.md` — Implementation handoff document.
  - `docs/roadmap/reviews/P05_review.md` — Carried P05 audit report documenting open browser issues.
  - `scripts/p06_crash_check.py` — Process-crash injection fixture testing 12 real crash/restart cases.
  - `tests/test_durable_jobs.py` — 23 unit and integration tests for migration, WAL, recovery, budgets, and security boundaries.
- **Git Hygiene:** No dirty untracked secrets, no binary churn, no modifications outside the P06 durable jobs and tasks scope. Original worktree (`D:\VOICE AI`) on `audit/p00-windows-baseline` remains untouched.

---

## 2. Windows Test and Verification Results

All tests were executed natively on Windows 11 Home Single Language (OS Build 10.0.26300) using Python 3.12.3 in `D:\VOICE AI-P06\.venv`:

| Suite / Check | Command | Observed Result | Verdict |
|---|---|---|---|
| **Focused Unit Tests** | `.\.venv\Scripts\python.exe -B -m unittest tests.test_durable_jobs -v` | **23/23 tests passed** in 1.432s | **PASS** |
| **Crash Injection Fixture** | `.\.venv\Scripts\python.exe -B scripts/p06_crash_check.py --run` | **12/12 real process-crash cases passed**; disposable files verified | **PASS** |
| **Full Regression Suite** | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` | **566/566 tests passed** in 101.398s + **16/16 offline voice smoke tests passed** | **PASS** |
| **UI Consolidation** | `$env:QT_QPA_PLATFORM='offscreen'; python -m unittest tests.test_ui_consolidation -q` | **13/13 tests passed** in 2.610s | **PASS** |
| **Reviewer Negative Checks** | Scratch script verifying tampered plan, mutated tool spec, actor spoofing, expired deadlines, and attacker cancellation | **6/6 negative paths failed closed** with explicit `JobBlocked` reasons | **PASS** |

### Verified Crash Injection Scenarios (`scripts/p06_crash_check.py`)
1. **Simulated External Send (`fixture.send`, non-idempotent):**
   - Crash after `created` (exit 70): Reopened process cleanly executed and verified (1 effect total).
   - Crash after `dispatching` (exit 71): Abandoned mid-dispatch; recovered into `unknown_reconcile` (0 effects, replay blocked).
   - Crash after `effect_returned` (exit 72): Handler completed (1 effect) but ack not committed; recovered into `unknown_reconcile` (1 effect, replay blocked, zero duplicates).
   - Crash after `acknowledged` (exit 73): Step ack committed before crash; recovered into `verified` (1 effect total, step not repeated).
2. **Simulated File Modification (`fixture.file_change`, non-idempotent):**
   - Exact same 4-phase behavior as send: 0/1 effects maintained, zero duplicate writes, uncertain states blocked from replay.
3. **Simulated Read/Observation (`fixture.read`, idempotent):**
   - All 4 stages recovered with 0 external effects; safe idempotent reads.

---

## 3. PRD & Architecture Compliance Analysis

| Requirement | Contract Ref | Implementation & Audit Observations | Status |
|---|---|---|---|
| **Persistent Journal & Checkpoints** | `REQ-JOB-01`, Section 6.2/6.4 | SQLite WAL schema version 3 adds `schema_migrations`, `jobs`, `job_steps`, `job_events`, and `job_checkpoints`. DDL executes atomic statements inside `BEGIN IMMEDIATE` (avoiding SQLite implicit commits from `executescript`). Downgrade of newer versions (>3) throws `RuntimeError`. | **COMPLIANT** |
| **Budgets, Deadlines & Backoff** | `REQ-JOB-02`, Section 6.2 | `JobBudget` enforces bounded steps (max 32 default, 128 ceiling), attempts (max 64 default, 256 ceiling), and wall time (300s default, 3600s ceiling). Deadlines are checked before dispatch and enforced during execution via cooperative cancellation timers. Transient idempotent retries use exponential backoff (`min(1.0, 0.1 * (2 ** attempt))`). | **COMPLIANT** |
| **Idempotency & Safe Restart** | `REQ-JOB-03`, `AC-11`, Section 6.3 | Abandoned non-idempotent steps transition to `unknown_reconcile` on restart, preventing blind replay. Recovery requires the authenticated caller to supply the exact original `ExecutionPlan`, validating `plan_hash` and tool `spec_hash`. | **COMPLIANT** |
| **Single Active Runner Guarantees** | Section 6.3 | Partial unique index `jobs_one_runner` on `jobs((1)) WHERE status IN ('running','waiting_owner','paused','pause_requested')` ensures transactional exclusivity across all processes. Process identity combines UUID, OS PID, and Win32 process creation timestamp (`process_birth`) to prevent PID-reuse race conditions. | **COMPLIANT** |
| **Telemetry & Secret Redaction** | Section 6.4 | Journal tables omit prompts, step descriptions, arguments, credentials, and evidence data payloads. `job_steps` stores only tool names, spec hashes, and hashed evidence IDs (`sha256(evidence_id)`). Status publication (`_publish`) emits only `job_id`. | **COMPLIANT** |
| **Tasks UI Integration** | Section 6.2, P06 handoff | Added `TasksPage` to PySide6 workspace with live table of job IDs, tools, status, and step counts. Refresh driven by `JobStore` event subscriptions plus a 2-second fallback timer. Pause/resume/cancel wired through `CompanionController`. | **COMPLIANT** |

---

## 4. Findings and Architectural Risks

### Blocker Findings
*None observed.*

### High Severity Findings
*None observed.*

---

### Medium Severity Findings

#### M1 — Hardcoded `web.` Tool Prefix in Replay and Resume Safety Logic
- **Location:** `asher/agent/jobs.py:249-250`, `asher/agent/loop.py:348-350`
- **Observed:**
  In `JobStore.claim`:
  ```python
  if saved['status'] in ('dispatching', 'paused', 'failed', 'cancelled') and (not saved['idempotent'] or step.call.tool_name.startswith('web.')):
      raise JobBlocked('Uncertain operation requires external reconciliation')
  ```
  And in `AgentLoop.resume_paused`:
  ```python
  if previous and previous.outcome is ActionOutcome.PAUSED and (
      not definition or not definition.idempotent or step.call.tool_name.startswith('web.')
  ):
      return [ExecutionUpdate('paused', 'External reconciliation is required; this operation will not be replayed.', ...)]
  ```
- **Risk Analysis:**
  The intention is sound: preventing generic resume from replaying browser actions (e.g., navigating after a solved CAPTCHA or re-submitting a form). However, hardcoding `step.call.tool_name.startswith('web.')` couples the core job store and execution loop directly to a string naming convention. If browser tools are renamed (e.g. `browser.navigate`, `playwright.fill`), or if a future plugin registers web tools under a different prefix, this check will be silently bypassed, falling back solely to the `idempotent` boolean flag. Conversely, an idempotent read-only tool named `web.status` would be erroneously blocked from generic resume if paused.
- **Expected / Minimal Fix:**
  Add a declarative property to `ToolDefinition` (and/or `ToolPolicy`), e.g., `reconcile_on_pause: bool = False` or `requires_external_reconciliation: bool = False`, defaulted to `True` on stateful browser tools. The loop and job store should inspect that property rather than matching on string prefixes.

---

#### M2 — Global Database-Level Serialization Across Paused / Waiting Jobs
- **Location:** `asher/agent/jobs.py:28-29`
- **Observed:**
  ```sql
  CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_runner ON jobs((1))
   WHERE status IN ('running','waiting_owner','paused','pause_requested');
  ```
- **Risk Analysis:**
  The unique index includes `'waiting_owner'` and `'paused'`. If Job A is paused awaiting owner input or strong authentication, any subsequent request from the owner to start an independent quick tool or task will fail immediately with `JobBlocked('Job already exists or another execution owns this database')`.
  For P06's single-task desktop scope, this safely prevents race conditions. However, looking ahead to P07 and P08 (autonomous project supervisor running alongside interactive voice commands), a global database lock on paused/waiting jobs will prevent concurrent background project work from coexisting with interactive foreground voice tasks.
- **Expected / Minimal Fix:**
  For P07, scope the concurrency lock to the execution channel or project profile (e.g., separate interactive voice tasks from background project supervisor tasks, or limit the partial unique index to `status = 'running'`).

---

### Low Severity Findings

#### L1 — Duplicate Navigation Icon for Tasks View and Silent No-Op on Empty Cancel
- **Location:** `asher/ui/views/workspace.py:17`, `asher/ui/views/tasks_view.py:75-78`
- **Observed:**
  1. `NAV_ITEMS` in `workspace.py` maps both `"Tasks"` and `"Activity"` to the icon key `"activity"`.
  2. In `TasksPage.cancel_selected()`, if the user clicks the "Cancel selected" button without selecting a row (`self.table.currentRow() == -1`), the method silently no-ops without providing feedback.
- **Expected / Minimal Fix:**
  Assign a dedicated icon key (e.g. `"tasks"` or `"queue"`) in `NAV_ITEMS`, and add user-facing feedback in `cancel_selected` (e.g., `self.note.setText('Select a task to cancel.')`).

---

### Informational & Platform Gates

#### I1 — Windows Hardware and Upstream P05 Limitations
- **Hardware Gates:** In accordance with the PRD protocol, hardware-dependent components (physical microphone ASR, real Windows Hello biometrics, and 3D WebGL Three.js canvas) were not executed in this software-focused journal phase. Deterministic offscreen fallbacks and mock authenticators were used.
- **Carried P05 Defects:** As noted in the P06 handoff, the carried review `docs/roadmap/reviews/P05_review.md` remains FAIL due to open browser policy, credential, redirect, and download issues. While P06 correctly prevents generic resume from blindly replaying browser steps, it does not resolve the underlying P05 browser tool defects. Consequential live browser tasks remain gated until P05 findings are remediated.

---

## 5. Summary Verdict and Recommendation

- **Verdict: PASS WITH RISKS.**
- **Rationale:**
  1. All core P06 requirements (`REQ-JOB-01`, `REQ-JOB-02`, `REQ-JOB-03`, Section 6.2–6.4, `AC-11`) are fully implemented and verified on Windows 11.
  2. Real crash-and-restart fixtures (12/12) prove zero duplicate side effects for non-idempotent operations, with uncertain steps correctly diverted to `unknown_reconcile`.
  3. No secrets, arguments, or raw prompts leak into the journal tables or telemetry events.
  4. The 566-test regression suite, focused durable jobs suite, and negative-path checks pass cleanly (exit 0).
  5. The identified risks (hardcoded `web.` prefix and global single-runner constraint) are non-blocking for P06 and clearly scoped for refactoring in P07/P08.

**Recommended Next Step:**
Proceed to define **P07: Project supervisor core, agent adapter contracts, and Git verification**, transitioning `web.` prefix checks to declarative tool metadata and scoping task concurrency appropriately.