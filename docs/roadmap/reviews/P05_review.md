# Independent review — P05

**Verdict: FAIL.** The implementation's “COMPLETED AND VERIFIED ON WINDOWS” claim
is not supported by the independently exercised security, cancellation and
verification paths. Review date: 2026-11-05 (Asia/Calcutta).

## Reviewed revision and scope

- Worktree: `D:\VOICE AI-P05`; branch `feature/p05-playwright-operator`.
- HEAD: `bc2870b5f724c7f36b02c96508194d2c74cda082`.
- Parent/baseline: `cf3b6b3` (committed accumulated P01–P04 overlay).
- Initial `git status --short`: empty. Initial `git diff --stat`: empty.
- Reviewed committed diff: `git diff HEAD~1 HEAD`: 11 files, 2,367 insertions.
- Actual P05 paths: `asher/agent/controller.py`, `asher/agent/loop.py`,
  `asher/testing/__init__.py`, `asher/testing/web_fixture.py`,
  `asher/tools/catalog.py`, `asher/tools/playwright_browser.py`,
  `docs/RELEASE_NOTES.md`, `docs/roadmap/handoffs/P05.md`,
  `requirements-optional.txt`, `scripts/p05_live_check.py`,
  `tests/test_playwright_browser.py`.
- No implementation or existing test file was edited. This review and ignored
  `logs/p05-review/` reproduction scripts/results are the reviewer additions.
  Original owner worktrees were not reset, committed, merged or changed.

Contract consulted: root `ASHER_PRD.md`, especially REQ-WEB-01–05, P05 acceptance,
REQ-AG-05–07 and sections 9.1–9.3; P05 handoff; actual registry/policy/controller/UI
paths and test source. The changed paths are relevant to the phase; the problem
is behavior, not unrelated scope expansion.

## Findings, ordered by severity

### B1 — Blocker: arbitrary browser mutations bypass exact approval

**Location:** `asher/tools/playwright_browser.py:647`, `PlaywrightTools.definitions`
(`web.act`); `_dispatch_cmd:393–408`; `security/policy.py::PolicyEngine.evaluate`.

**Observed:** A real registry call from a TRUSTED session with only `public_web`
permission executed a click on the disposable fixture, without confirmation.
All click/fill/select/check actions are HARMLESS_LOCAL, including arbitrary submit
buttons. The same policy permits SHARED_LOCAL callers. An allowlisted site does
not make its send/delete/purchase/authorization buttons harmless.

**Expected/minimal fix:** Separate reads from writes; require concrete, target-bound
approval for consequential actions and block unsupported credential/payment actions.
Do not infer risk solely from a generic click. Bind authorization to the page,
session, action and reviewed scope; test external-submit denial through the registry.
PRD sections 9.1/9.3 and REQ-WEB-05 are violated.

### B2 — Blocker: unapproved downloads overwrite protected data through aliases

**Location:** `playwright_browser.py:100` (`resolve_safe_path`), `:440`
(`download.save_as`), `:671` (`web.download` policy), `:933` (`verify_download`).

**Observed:** In an owned temporary directory, create `protected.txt` with a sentinel,
add it to protected_paths, and create hard link `alias.txt`. A TRUSTED/public_web
registry download to the alias returned VERIFIED without approval and changed the
protected sentinel. Only disposable fixture data was used. Existing destinations
are silently overwritten; the new resolver omits P03's hard-link/reparse/ADS guards.

**Expected/minimal fix:** Reuse hardened P03 path protections, refuse existing
destinations with exclusive creation, preserve protected objects through aliases,
and apply appropriate write/device-auth policy. Stage and publish safely without
unconfirmed overwrite. Add real Windows hard-link/junction/ADS and denied-root tests.
Also bind download verification to the actual receipt/hash and expected artifact:
the current verifier computes a hash but only tests `size > 0`.

### B3 — Blocker: checkpoint handling exposes and modifies password fields

**Location:** `playwright_browser.py:140` (`detect_checkpoints`), `:393–418`
(action precedes checkpoint detection), `:451–468` (`inspect`), `:517` (`verify`).

**Observed:** Opening the local fixture's password page paused as expected. Calling
`web.inspect` on its password input nevertheless returned the synthetic password
as `element_value`. A `web.act` fill changed that field *before* returning PAUSED.
The probe logs only booleans; no real credential was read or written. Detection
exceptions fail open, and only the first matching field is checked for visibility.

**Expected/minimal fix:** Fail closed before any action/read when a checkpoint is
present or cannot be inspected. Never return password/OTP/secret input values,
including through verifier mismatch messages. Recheck immediately before action;
cover frames, dynamically appearing barriers, WebAuthn/payment and inspection
errors. Redact token-bearing URLs before evidence/UI/audit output. Do not automate
the checkpoint as the existing test's “Simulate Manual Solution” action does.

### H1 — High: domain policy does not guard redirects or subsequent actions

**Location:** `playwright_browser.py:323–376` (context creation/navigation),
`:755` (`open_url` validation), `:839` (`act`).

**Observed:** Allow only `127.0.0.1`. Direct `http://localhost:<port>/outside` was
correctly denied. An allowed URL returning HTTP 302 to that denied hostname was
actually requested by Chromium; the local server recorded it. Although open
eventually returned FAILED, a subsequent registry `web.act` on the denied page
succeeded. No external domain or private network service was contacted.

**Expected/minimal fix:** Enforce domain/scheme policy before network dispatch,
including redirect chains, frames, popups, downloads and subresources according
to explicit policy. Revalidate the active page before every operation; quarantine
a blocked navigation. Tests must assert the denied server received zero requests,
not merely that a later verifier failed. No route/request interception exists here.

### H2 — High: cancellation leaves queued/in-flight actions executing; teardown is incomplete

**Location:** `playwright_browser.py:271` (`_worker_loop`), `:552` (`execute`),
`:580` (`worker.close`), `:1103` (`web.close`);
`asher/ui/companion_adapter.py:1404` (application close).

**Observed:** A fixture reveals a button after 900 ms. Begin a click, cancel at
200 ms, observe CancelledError, then independently inspect: the button's effect
occurred after cancellation. The worker remained alive after cancellation and
after `web.close`. The queued command carries no cancellation token. `web.close`
closes context only and suppresses errors; app shutdown has no browser teardown
hook. Explicit `worker.close()` was used to clean up reviewer-owned resources.

**Expected/minimal fix:** Cancel/reject queued work, stop in-flight work through a
bounded owned lifecycle, and discard stale request replies. Reconcile unknown
effects, never report clean shutdown on swallowed failure, and wire teardown into
controller/application close. Test delayed side effects, actual owned-process
cleanup and shutdown timeout. The supplied cancellation test cancels *before*
starting; its “terminates_worker” test never asserts worker termination.

### H3 — High: empty and stale evidence can certify invented goals

**Location:** `playwright_browser.py:495–532`, `:801` (`verify_open`),
`:1032` (`confirm_page_postcondition`).

**Observed:** On an ordinary local page, registry call
`web.verify({"postcondition":"Imaginary record saved; no predicates supplied"})`
returned VERIFIED. `matched` starts true and no predicate is required. URL checks
use substring matching. Both registered page verifiers trust the handler's
existing evidence rather than reading the browser again; `verify_open` even
accepts broad path containment and a special `/checkpoint` path exception.

**Expected/minimal fix:** Require meaningful typed predicates, exact normalized
URL/value semantics and unique locators; bind observations to the page/request/
attempt. Independently reread in the registered verifier. No-predicate, stale-page,
wrong-record, duplicate-locator and mismatch cases must never return VERIFIED.
The fixture's echoed “record saved” page alone is not proof of durable persistence.

### H4 — High: generic resume replays uncertain non-idempotent operations

**Location:** `asher/agent/loop.py:289` (`resume_paused`), `_run_active:145–171`;
`asher/agent/controller.py:676`.

**Observed deterministic reproduction:** Register a non-idempotent fixture handler
that counts dispatches and returns PAUSED/timeout after an uncertain write. Start
the plan, then call `resume_paused` with the same session. Dispatch count changes
from 1 to 2 with zero reconciliation calls. The new resume function clears every
pause and reruns the same step, not just a safely reconciled browser checkpoint.

**Expected/minimal fix:** Model pause reason and dispatched state explicitly;
reobserve the checkpoint/effect before continuation. Unknown mutation completion
must not replay on a generic resume. Keep P01 non-idempotent protection intact,
including browser submits that trigger a checkpoint after dispatch.

### H5 — High: owner handoff is not reachable through the normal desktop flow

**Location:** `asher/tools/catalog.py:81`, `playwright_browser.py:40`,
`_checkpoint_paused_result:1148`; `controller.py:676` and UI call sites.

**Source-confirmed, not a manual owner-auth test:** Production defaults to headless
Chromium yet tells the owner to complete verification “in the browser window.”
Repository search finds `resume_paused` only in its controller/loop definitions
and their internal call, not in the desktop UI/typed request handling. The test
invokes loop methods directly and programmatically clicks its fake solution.

**Expected/minimal fix:** Provide a visible, owned handoff and an explicit UI/text
resume path bound to the paused request/session. Observe clearance without
replaying a possibly completed action. Exercise the real UI/controller continuation.
Actual owner-operated login/MFA handoff is **NOT RUN**, not proven by the fixture.

## Additional risks and coverage gaps

- Source-level risk: one `PlaywrightTools` worker/context is shared by all sessions
  in a registry, including the fixed `persistent` profile. Worker commands carry
  no actor/session ownership. Cross-session access to authenticated page state
  needs a denial fixture and isolation; this review did not use real profiles.
- The only new pin is `playwright==1.64.1`; `pip check` passed. No broad dependency
  upgrade was observed. Browser provisioning/release packaging, browser-version
  availability and lifecycle on actual app exit remain qualification gaps.
- Screenshot uses SENSITIVE policy, but fallback-only gating and credential-page
  privacy are not demonstrated. Existing screenshot targets can also be overwritten.
- Supplied happy-path tests largely call handlers directly, bypassing registry
  policy. The new review probes deliberately use the real registry and restricted
  session. No source changes were needed to reproduce the defects.

## Verification record

Commands executed on Windows in the P05 worktree:

| Command | Result |
| --- | --- |
| `.\.venv\Scripts\python.exe -B -m unittest tests.test_playwright_browser -v` | Exit **0**, 20 tests, 13.696 s. `logs/p05-review/focused.txt`. |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` | First run exit **1**, 543 tests / 98.899 s. Existing timeout test measured 0.2643062 s against <0.15 s while other review checks ran concurrently. This is an observed failure, not attributed to P05 without further evidence. `logs/p05-review/full.txt`. Serial rerun recorded below. |
| `.\.venv\Scripts\python.exe -B logs/p05-review/repro.py` | Exit **0**: local Chromium probes reproduced B1–B3/H1–H3; direct denied-domain control passed. `repro-results.json`. Exit zero means probes completed, **not** acceptance passed. |
| `.\.venv\Scripts\python.exe -B logs/p05-review/resume_repro.py` | Exit **0**: deterministic non-idempotent replay reproduced H4 (1→2 dispatches). `resume-results.json`. |
| `.\.venv\Scripts\python.exe -m pip check` | Exit **0**, no broken requirements. |
| `git diff --check` before review document | Exit **0**. |

The isolated full-suite rerun also exited **1**: **543 tests / 140.566 s**, two
failures in `test_import_safety.ImportSafetyTests.test_upgrade_verifier_accepts_safe_wake_boundary`
(`verify_upgrade.main()` returned 1) and
`test_tools_safety.ToolSafetyTests.test_registry_timeout_returns_without_waiting_for_handler`
(0.3226323 s versus <0.15 s). Log: `logs/p05-review/full-serial.txt`.
The reviewer ran no other browser qualification suite concurrently with this
second run. Root causes are unresolved; these are not asserted to be introduced
by P05. No third full rerun or unrelated code fix was attempted. Both failures
occurred before the script's legacy smoke stage, so that stage was **NOT RUN**
in these full-suite attempts. The implementer's older green result was not reproduced.

Final working-tree status: only `?? docs/roadmap/reviews/P05_review.md`;
`git diff --stat` remains empty because this is a new, untracked review file.
No tracked source/test changes. Final `git diff --check`: exit **0**.

All hostile cases were confined to disposable local fixture pages, temporary
files and synthetic values. No real credentials, user files or third-party sites
were used. These Windows browser tests do not establish manual login/MFA/payment
handoff, packaged release behavior or blanket “zero orphan” production guarantees.

## Narrow fix prompt for the original implementer (Antigravity)

> Review `docs/roadmap/reviews/P05_review.md` at P05 HEAD `bc2870b` and reproduce
> `logs/p05-review/repro.py` and `resume_repro.py`. Do not change policy to make tests
> pass. Fix only B1–B3 and H1–H5: consequential action authorization; exclusive,
> hardened download paths; pre-action checkpoint/secret guards; pre-request domain
> enforcement; cancellation and owned teardown; real exact independent predicates;
> reason-aware reconciliation before resume; and visible owner UI continuation.
> Add denied cases through the real registry and delayed-action cancellation tests.
> Preserve P01–P04 behavior and avoid dependency upgrades. Replace the handoff's
> blanket completion claim with measured results and remaining manual gates.
> Return a bounded diff and exact test logs for independent rerun; do not push/merge.

This prompt is prepared for the original implementer. No addressable Antigravity
agent session is available in this review, so no external delivery or completed
fix is claimed. No fixes have been applied or accepted; relevant checks must be
independently rerun after the implementer returns a revised diff.
