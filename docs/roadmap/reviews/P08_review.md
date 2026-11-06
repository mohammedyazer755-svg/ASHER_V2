# Independent review — P08: Live Codex + Antigravity supervision adapters

**Verdict: PASS WITH RISKS.**\
Review date: 2026-11-06 (Asia/Calcutta).\
Reviewer: Antigravity (Independent Audit Agent).\
Worktree under review: `D:\VOICE AI-P08` on branch `feature/p08-live-agent-adapters`.\
Reviewed commit: `ecc22f7` (`feat(p08): add guarded Codex proposals and durable provider evidence`).\
Baseline parent commit: `8a535ec` (`feat(p07): add scoped mock project supervisor`).

---

## 1. Reviewed Revision and Git State

- **Worktree:** `D:\VOICE AI-P08` (Branch: `feature/p08-live-agent-adapters`)
- **Reviewed Commit Range:** `8a535ec..ecc22f7` (16 files changed, +1425 / -13 lines)
- **Production Changes:**
  - `asher/agent/codex_adapter.py` (new, +282 lines) — Version-pinned Codex CLI exec adapter (`0.164.0-alpha.11.1`), proposal AST validator, read-only staging folder, sandbox flags, quota backoff, and local reconciliation.
  - `asher/agent/codex_transport.py` (new, +95 lines) — Bounded JSONL subprocess runner, bounded stdin/stdout queues, cancellation binding, and environment sanitization (`cli_environment`).
  - `asher/agent/antigravity_adapter.py` (new, +22 lines) — Honest manual fallback adapter reporting unsupported status when `agy` agent CLI is absent and directing owners to reviewed manual handoff.
  - `asher/agent/provider_store.py` (new, +71 lines) — Schema version 5 additions (`coding_sessions`, `coding_attempts`), durable idempotency key reservations, prompt hashes, and cooldown tracking.
  - `asher/agent/project_contracts.py` (+17, -5 lines) — Added `allow_cloud: bool = False` to `ProjectProfile`, expanded `AgentCapabilities` with provider identity and supported operation flags.
  - `asher/agent/project_supervisor.py` (+65, -8 lines) — Provider capability probing, manual handoff text generator, cloud consent checks, read-only session reconciliation, and provider outcome reporting.
  - `asher/agent/controller.py` (+19, -0 lines) — Added `project_capabilities`, `reconcile_project`, and `project_handoff` endpoints to `CompanionController`.
  - `asher/tools/catalog.py` (+9, -2 lines) — Lazy instantiation of `CodexAdapter` and `AntigravityAdapter` when configured in profiles.
  - `asher/storage.py` (+6, -2 lines) — Incremented `SCHEMA_VERSION` to 5, added `PROVIDER_SCHEMA` migration inside atomic `BEGIN IMMEDIATE` block.
- **Verification & Documentation:**
  - `tests/test_coding_adapters.py` (new, +317 lines) — 21 focused unit and contract tests.
  - `scripts/p08_live_check.py` (new, +72 lines) — Live CLI probe and Windows Hello-gated smoke check.
  - `scripts/p08_restart_check.py` (new, +86 lines) — Process crash/restart fixture covering 5 lifecycle checkpoints.
  - `docs/roadmap/handoffs/P08.md` — Implementation handoff document.
  - `docs/roadmap/CHANGELOG.md` — Changelog entry.
  - `docs/roadmap/reviews/P07_review.md` — Carried P07 review report.
- **Git Hygiene:** Clean working tree; no uncommitted dirty files, no secret leakage.

---

## 2. Windows Test and Verification Results

All tests were executed natively on Windows 11 Home Single Language (OS Build 10.0.26300) with Python 3.12.3 in `D:\VOICE AI-P08\.venv`:

| Suite / Check | Command | Observed Result | Verdict |
|---|---|---|---|
| **Focused Coding Adapter Tests** | `python -m unittest tests.test_coding_adapters -v` | **21/21 tests passed** in 11.905s | **PASS** |
| **Provider Capability Probe** | `python scripts/p08_live_check.py --probe` | Probed Codex & Antigravity; reported truthful capabilities and fail-closed reasons | **PASS** |
| **Process Crash & Restart Fixture** | `python scripts/p08_restart_check.py --run` | **5/5 crash stages passed** (`submission_intent`, `session_observed`, `provider_returned`, `patch_intent`, `patch_applied`); all reopened as `unknown`; **zero replayed submissions** | **PASS** |
| **Full System Regression Suite** | `powershell.exe -File .\run_tests.ps1` | **619/619 tests passed** in 112.781s + **16/16 offline voice smoke tests passed** | **PASS** |
| **Reviewer Negative Checks** | Independent script testing cloud consent, Antigravity rejection, AST malicious code rejection, secret detection, and idempotency key conflict | **6/6 negative paths failed closed** with explicit error reasons | **PASS** |

---

## 3. PRD & Contract Compliance Analysis

| Requirement | Contract Ref | Implementation & Audit Observations | Status |
|---|---|---|---|
| **Distinct Adapters** | `REQ-SUP-08`, Section 6.2 | Codex and Antigravity are implemented as separate adapters (`CodexAdapter`, `AntigravityAdapter`) with independent capability negotiation rather than assuming API parity. | **COMPLIANT** |
| **No Scraping Private Stores** | Section 497 | No private chat databases, IDE extension storage, or internal token files are accessed. Codex CLI is invoked strictly via public flags (`exec --json --output-schema`). | **COMPLIANT** |
| **Cloud Consent & Secret Defense** | `REQ-SUP-04`, Section 9 | `ProjectProfile.allow_cloud` defaults to `False`; live profiles reject execution without explicit cloud consent. Source files and prompts are scanned for secrets via `contains_prohibited_secret` before transmission. Provider environment is scrubbed (`cli_environment`). | **COMPLIANT** |
| **Read-Only Staging & Sandbox** | Section 6.5, 497 | Codex CLI runs in an isolated temporary directory with `--sandbox read-only`, `-c approval_policy="never"`, `-c web_search="disabled"`, and disabled shell/subagent tools. The provider never directly writes to the repository. | **COMPLIANT** |
| **AST Code Safety Validation** | Section 7, 9 | `validate_proposal_code` parses model-returned replacements into a Python AST, strictly disallowing imports, calls, dynamic eval, decorators, type annotations, and top-level execution. Only pure function definitions can be auto-applied. | **COMPLIANT** |
| **Durable Submission Ledger** | `REQ-SUP-07`, Section 6.4 | Schema 5 (`coding_sessions`, `coding_attempts`) commits intent before process launch. Idempotency keys are durable; conflicting keys reject execution; reopened sessions fail closed without duplicate external submissions. | **COMPLIANT** |
| **Manual Handoff Fallback** | Section 497 | For unsupported providers (Antigravity when `agy` is absent), `project_handoff` outputs sanitized goal/baseline prompts for manual owner review, explicitly instructing the owner to paste it themselves. | **COMPLIANT** |

---

## 4. Findings and Architectural Risks

### Blocker / High Findings
*None observed.*

---

### Medium Severity Findings

#### M1 — Restrictive AST Filter Precludes Real-World Python Projects
- **Location:** `asher/agent/codex_adapter.py:34-60` (`validate_proposal_code`)
- **Observed:**
  `validate_proposal_code` rejects any proposal containing `ast.Import`, `ast.ImportFrom`, `ast.Call`, `ast.Attribute`, `ast.ClassDef`, decorators, or default argument expressions.
- **Risk Analysis:**
  This strict filter guarantees that auto-applied code cannot execute malicious top-level code or invoke dangerous APIs when imported during test execution. However, it restricts automatic live proposals to pure mathematical or logic function bodies (`def add(a, b): return a + b`). Any project code importing libraries (e.g. `import math`, `import re`), defining classes, or calling helper functions will fail validation with `ValueError('Live code capabilities require manual review')`.
- **Recommendation for P09/P12:**
  Maintain this pure-function restriction for the initial exec adapter, but plan an OS-level sandbox / isolated process container (as planned in P12) to permit broader real-world code changes safely.

---

#### M2 — Exact Alpha Version Pinning of Codex CLI
- **Location:** `asher/agent/codex_adapter.py:26, 84-86`
- **Observed:**
  ```python
  SUPPORTED_VERSION = '0.164.0-alpha.11.1'
  if version != 'codex-cli ' + SUPPORTED_VERSION:
      return replace(unavailable, reason='Codex version has not passed this adapter contract.')
  ```
- **Risk Analysis:**
  Exact string equality against `0.164.0-alpha.11.1` ensures that untested CLI builds cannot introduce behavioral drift or bypass security flags. However, minor alpha updates from OpenAI will immediately cause the adapter to fail closed with "version has not passed this adapter contract".
- **Recommendation:**
  In future releases, transition to a semantic version range or a probe-driven capability validation test to avoid fragile version locks on rapid-release alpha tools.

---

#### M3 — Antigravity Adapter is Strictly Manual Fallback
- **Location:** `asher/agent/antigravity_adapter.py:7-22`
- **Observed:**
  Because the standalone `agy` agent CLI is not present on PATH, `AntigravityAdapter.probe_capabilities()` always returns `submit=False`.
- **Risk Analysis:**
  This is truthful and PRD-compliant ("Provide manual reviewed prompt-handoff fallback when unsupported"), but owners expecting automated Antigravity execution will be limited to reviewed manual text export until an officially supported agent CLI is installed.

---

### Low Severity Findings

#### L1 — Fixed Local Quota Backoff Duration
- **Location:** `asher/agent/codex_adapter.py:192`
- **Observed:**
  On detecting a quota/429 error, the adapter records a fixed `retry_after = 300` seconds because the CLI JSONL output does not include a standardized `Retry-After` reset timestamp.
- **Risk Analysis:**
  Local 300s backoff prevents aggressive retry loops, but may not reflect the actual upstream account reset window. The adapter appropriately returns `UNKNOWN` after cooldown expiry rather than claiming automatic quota recovery.

---

### Informational & Platform Gates

#### I1 — Windows Hardware and Upstream P05 Limitations
- **Hardware Gates:** Hardware-dependent voice microphone ASR, real biometric Windows Hello enrollment, and 3D WebGL Three.js orb rendering were not executed in this software-only coding adapter phase.
- **Carried P05 Defects:** Unresolved P05 browser review defects remain open upstream; P08 does not invoke browser automation.

---

## 5. Summary Verdict and Recommendation

- **Verdict: PASS WITH RISKS.**
- **Rationale:**
  1. P08 meets all core PRD requirements (`REQ-SUP-08`, Section 6.2–6.5, Section 495–498, Section 9).
  2. The Codex adapter enforces exemplary defense-in-depth: read-only staging, disabled features, environment sanitization, pure-function AST validation, and independent Git diff/test verification.
  3. Antigravity truthfully reports unsupported when `agy` is absent and falls back to manual handoff.
  4. Real process crash injection tests (5/5 stages) prove zero duplicate submissions.
  5. The entire 619-test regression suite, 21 focused coding adapter tests, and reviewer negative checks pass cleanly on Windows 11.
  6. The risks (pure-function AST constraint, exact alpha version lock) are sound, documented defensive decisions for this milestone.

**Recommended Next Step:**
Proceed to **P09: Local/cloud planning, model routing, and contextual dialogue**, building the goal decomposition engine and capability atlas on top of these verified adapters.
