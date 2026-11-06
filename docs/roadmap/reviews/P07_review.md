# Independent review — P07: Agent-agnostic project supervisor with mock adapter

**Verdict: PASS WITH RISKS.**\
Review date: 2026-11-06 (Asia/Calcutta).\
Reviewer: Antigravity (Independent Audit Agent).\
Worktree under review: `D:\VOICE AI-P07` on branch `feature/p07-project-supervisor`.\
Reviewed commit: `8a535ec` (`feat(p07): add scoped mock project supervisor`).\
Baseline parent commit: `637b2c3` (`baseline: carry reviewed P06 durable job implementation into P07`).

---

## 1. Reviewed Revision and Git State

- **Worktree:** `D:\VOICE AI-P07` (Branch: `feature/p07-project-supervisor`)
- **Reviewed Commit Range:** `637b2c3..8a535ec` (13 files changed, +1374 / -5 lines)
- **Production Changes:**
  - `asher/agent/project_contracts.py` (new, +155 lines) — `ProjectProfile`, `TestCommand`, `CodingAgentAdapter` protocol, `AgentStatus`, Windows path validation (`relative_path`, `confined_file` with reparse/ADS/hard-link rejections).
  - `asher/agent/mock_coding.py` (new, +69 lines) — Deterministic `MockCodingAgentAdapter` replaying turns, deduplicating idempotency keys, and binding patch application to confined paths.
  - `asher/agent/project_git.py` (new, +165 lines) — Defensive `GitInspector` and `bounded_command`: process scrubbing, filter rejection, preflight cleanliness check, baseline identity check, scoped diff review, and test verification.
  - `asher/agent/project_store.py` (new, +78 lines) — Schema version 4 additions (`project_runs`, `project_events`), hash binds, and transactional reconciliation tied to P06's `JobStore`.
  - `asher/agent/project_supervisor.py` (new, +205 lines) — Registered `project.supervise` tool (RiskLevel `SENSITIVE`), prompt sanitizer, preflight checks, retry cap, independent git & test verifier.
  - `asher/agent/controller.py` (+12, -2 lines) — Exposes `project_reports(session)`, hooks supervisor reconciliation on startup, injects profiles/adapters into `ToolRegistry`.
  - `asher/tools/catalog.py` (+7, -2 lines) — Wires `ProjectSupervisor` into registry tool discovery.
  - `asher/storage.py` (+6, -2 lines) — Bumps `SCHEMA_VERSION` to 4, adds `PROJECT_SCHEMA` inside atomic `BEGIN IMMEDIATE` migration.
- **Verification & Testing Changes:**
  - `asher/testing/project_fixture.py` (new, +76 lines) — Disposable repository seeder, fixture controller, and scenario turns.
  - `scripts/p07_supervisor_check.py` (new, +86 lines) — 9 real scenario and subprocess crash injection checks.
  - `tests/test_project_supervisor.py` (new, +316 lines) — 32 focused tests for Git inspection, scopes, budgets, quotas, retries, and security boundaries.
  - `tests/test_durable_jobs.py` (+4, -2 lines) — Updated schema version assertion to match `SCHEMA_VERSION = 4`.
- **Git Hygiene:** Clean working directory; no untracked secrets, no temporary files left in git status.

---

## 2. Windows Test and Verification Results

All tests were executed natively on Windows 11 Home Single Language (OS Build 10.0.26300) with Python 3.12.3 in `D:\VOICE AI-P07\.venv`:

| Suite / Check | Command | Observed Result | Verdict |
|---|---|---|---|
| **Focused Supervisor Tests** | `python -m unittest tests.test_project_supervisor -v` | **32/32 tests passed** in 39.088s | **PASS** |
| **Supervisor Scenario & Crash Check** | `python scripts/p07_supervisor_check.py --run` | **9/9 scenarios passed** (5 mock outcomes + 4 real subprocess crash checkpoints) | **PASS** |
| **Full System Regression Suite** | `powershell.exe -File .\run_tests.ps1` | **598/598 tests passed** in 129.592s + **16/16 offline voice smoke tests passed** | **PASS** |
| **Reviewer Negative Checks** | Scratch script verifying secret in goal, dirty untracked repo, branch mismatch, protected test edit, byte budget | **5/5 negative paths failed closed** with explicit error reasons | **PASS** |

### Verified Crash & Recovery Scenarios (`scripts/p07_supervisor_check.py`)
- **Good patch:** Verified by independent Git readback and tests; 1 submission; report persisted.
- **Bad patch:** Independent tests exit non-zero; outcome marked `FAILED`; patch retained for review.
- **Out-of-scope patch:** Modifying unapproved files triggers `ScopeViolation`; test execution and retries blocked immediately.
- **Provider Quota (429):** Status transitions to `PAUSED`; generic resume will not blindly resubmit; requires owner review.
- **Bounded Repair:** 1 failed test triggers 1 evidence-based follow-up; repairs on attempt 2 (retries capped at 2).
- **Process Crashes (Exits 81–84):** Killed with `os._exit` at `created`, `submission_intent`, `submitted`, and `checked`. Upon reopening, all runs reconciled to `unknown_reconcile` with **zero duplicate submissions**.

---

## 3. PRD & Contract Compliance Analysis

| Requirement | Contract Ref | Implementation & Audit Observations | Status |
|---|---|---|---|
| **Project Profile Contract** | `REQ-SUP-01`, Section 6.2 | `ProjectProfile` validates existing canonical `repo_root` and `worktree`, branch identity, allowed relative paths, and protected paths (`.git`, `.env`, `.gitignore`, `.gitattributes`, `.gitmodules`, `tests`). Traversal (`..`), ADS streams (`:`), Windows reserved devices (`CON`, `NUL`), symlinks/reparse points (`0x400`), and hard links (`st_nlink != 1`) are rejected. | **COMPLIANT** |
| **Agent Adapter Contract** | `REQ-SUP-02`, Section 6.2 | `CodingAgentAdapter` protocol enforces `probe_capabilities`, `open_session`, `submit`, `get_status`, `fetch_artifacts`, `continue_session`, and `cancel`. Mock implementation deduplicates submission idempotency keys and enforces token cancellation. | **COMPLIANT** |
| **Agent Status Observation** | `REQ-SUP-03`, Section 6.3 | Monitors typed `AgentStatus`: `QUEUED`, `RUNNING`, `WAITING_INPUT`, `BLOCKED`, `QUOTA`, `COMPLETE`, `ERROR`, `UNKNOWN`, `CANCELLED`. Bounded polling (128 event ceiling); stale or out-of-order sequence numbers fail closed. | **COMPLIANT** |
| **Prompt Scoping & Redaction** | `REQ-SUP-04`, Section 6.5 | Prompts are structured JSON with goals, baseline commit, allowed files, and rules ("Do not commit, push, alter tests"). Goals containing secrets are rejected via `contains_prohibited_secret`. Only prompt hashes (`prompt_hash`) and output hashes (`output_sha256`) are persisted in SQLite; raw prompts and test outputs are omitted. | **COMPLIANT** |
| **Independent Verification** | `REQ-SUP-05`, `AC-12` | Agent's self-reported "complete" is never trusted. ASHER independently runs `git diff` against baseline HEAD and executes immutable test commands. Changed files must be an exact subset of `allowed_files`. Changes during testing or after execution invalidate completion. No automatic `git commit` or `git push` is ever executed. | **COMPLIANT** |
| **Bounded Auto-fix Loop** | `REQ-SUP-06` | Retries are strictly capped at 2 (`max_retries <= 2`, at most 3 total submissions). Follow-up prompts contain test counts, exit codes, and test output SHA-256 hashes (never raw stdout/stderr). Scope violations never trigger retries. | **COMPLIANT** |
| **Quota Pause & Safe Recovery** | `REQ-SUP-07`, `AC-13` | Quota transitions run to `paused` with next action "Owner review and adapter reconciliation required; no automatic replay". Post-crash reconciliation aligns with P06 `unknown_reconcile` and refuses automatic re-submission. | **COMPLIANT** |
| **Out-of-Scope Protection** | `AC-14` | Modifications to protected paths (e.g., `tests/test_app.py`, `.git`, `.env`) or unapproved files immediately raise `ScopeViolation`, blocking both test execution and follow-ups. | **COMPLIANT** |

---

## 4. Findings and Architectural Risks

### Blocker / High Findings
*None observed.*

---

### Medium Severity Findings

#### M1 — Unittest-Only Single-Interpreter Test Command Allowlist
- **Location:** `asher/agent/project_contracts.py:56-62`
- **Observed:**
  `TestCommand` enforces that `argv` strictly matches:
  ```python
  (str(Path(sys.executable).resolve()), '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py')
  ```
- **Risk Analysis:**
  This is a very strong defense-in-depth security boundary against command injection or arbitrary subprocess execution for P07. However, it completely prevents running pytest, tox, node/npm, or custom test paths. For real projects in P08/P09, a flexible yet secure validation model (e.g. validated script paths or containerized execution) will be required.
- **Expected / Minimal Fix:**
  Maintain this strict allowlist for the mock adapter in P07; design an explicit manifest-based command validator for P08 when external tools are introduced.

---

#### M2 — Worktree Hygiene Preflight Rejection on Any Ignored Files
- **Location:** `asher/agent/project_git.py:116-117`
- **Observed:**
  ```python
  if self.read('status', '--porcelain=v1', '-z', '--untracked-files=all', '--ignored=matching'):
      raise ValueError('Existing dirty or ignored work requires an isolated clean fixture; nothing was reset')
  ```
- **Risk Analysis:**
  Checking `--ignored=matching` ensures that no hidden or ignored files exist before delegation, protecting against secret poisoning or untracked payloads. However, real-world repositories almost always contain ignored directories (e.g. `.venv`, `node_modules`, `__pycache__`). Running `project.supervise` on an existing local working directory that has its own `.venv` will fail preflight.
- **Expected / Minimal Fix:**
  Document clearly that `project.supervise` requires a dedicated clean Git worktree (e.g. created via `git worktree add`), or distinguish permitted ignorable directories (like a project-local virtualenv) from unverified ignored files.

---

### Low Severity Findings

#### L1 — Path Canonicalization Comparison on Windows 8.3 Short Names
- **Location:** `asher/agent/project_contracts.py:88-89`
- **Observed:**
  ```python
  root = Path(self.repo_root).resolve(strict=True)
  if not root.is_dir() or root != Path(os.path.abspath(self.repo_root)) or Path(self.worktree).resolve(strict=True) != root:
      raise ValueError('Use the canonical existing repository worktree')
  ```
- **Risk Analysis:**
  On Windows, if `self.repo_root` is passed containing an 8.3 short name (e.g. `C:\Users\MOHAMM~1\...`), `Path.resolve()` expands it to the full name, while `os.path.abspath()` preserves the short name, causing `root != Path(os.path.abspath(...))` to trigger unexpectedly.
- **Expected / Minimal Fix:**
  Use `Path(self.repo_root).resolve(strict=True)` on both sides or ensure paths are resolved before instantiation.

---

### Informational & Platform Gates

#### I1 — Mock Scope & Platform Gates
- **Hardware Gates:** In accordance with the mock gate scope, physical microphone ASR, real Windows Hello biometrics, 3D WebGL orb rendering, and live external coding agent connections (Codex / Antigravity CLI/API) were NOT run or claimed. Tests appropriately used `MockCodingAgentAdapter` and synthetic authenticators.
- **Carried P05 Defects:** Unresolved P05 browser defects remain separate and open upstream. P07 does not invoke browser automation.

---

## 5. Summary Verdict and Recommendation

- **Verdict: PASS WITH RISKS.**
- **Rationale:**
  1. All P07 PRD requirements (`REQ-SUP-01` through `REQ-SUP-07`, Section 6.2–6.5, `AC-11`, `AC-12`, `AC-14`) are implemented with excellent Git isolation and test verification.
  2. The supervisor strictly treats coding agents as untrusted workers: changes are independently verified via Git diff, test commands run through a locked-down allowlist, and no commits or pushes are ever made.
  3. Real process crash injection tests (9/9) prove zero duplicate submissions upon recovery.
  4. Full regression suite (598/598), focused supervisor tests (32/32), and reviewer negative checks pass cleanly on Windows 11.
  5. The risks (strict unittest-only allowlist and pristine worktree requirement) are deliberate safety trade-offs appropriate for this mock vertical slice.

**Recommended Next Step:**
Proceed to **P08: Supported coding-agent integrations**, introducing capability discovery for live Codex/Antigravity CLI/APIs while strictly preserving these independent Git diff, test verification, and quota pause protections.
