# Independent review - P11 premium orb, overlay and project workspace

**Verdict: FAIL.** Reproduced integration defects remain despite green tests.
Physical GPU/microphone, interactive DPI and accessibility gates are not verified.
Reviewer: Codex. Date: 2026-11-06 (Asia/Calcutta).

## Revision and audit scope

Worktree `D:\VOICE AI-P11`, branch `feature/p11-premium-ux`, HEAD/baseline
`d65b523b38801bd030f006345ccfe7bdb2c900d6`. The implementation is staged and
uncommitted: **14 files, +1690/-73**. Index tree inspected:
`1c683e97e7653c5cddfad3f9106b960c34013d7b` (`git write-tree`).
Unstaged tracked diff is empty. Pre-existing untracked
`docs/roadmap/reviews/P10_review.md` was preserved. This review is a new file.
No production source, implementation staging, dependency or test was changed.

Actual implementation paths: `asher/ui/compact_overlay.py`,
`asher/ui/companion_adapter.py`, `asher/ui/controller.py`,
`asher/ui/views/{presentation,tasks_view,workspace}.py`,
`asher/ui/web_orb/orb.js`, `asher/ui/web_orb/ultron_exact/orbScene.js`,
`asher/ui/web_orb_widget.py`, `asher/ui/window.py`,
`docs/benchmarks/p11_ux_measurements.json`, `docs/roadmap/handoffs/P11.md`,
`scripts/p11_ux_benchmark.py`, `tests/test_p11_ux.py`.

Read root PRD REQ-UI-01 through 05, security requirements and P11, the P11
handoff/prompt, prior review, changed source and existing bridge, controller,
supervisor/report, state, policy, rendering and UI tests. No applicable AGENTS.md
was found. Original `D:\VOICE AI` remains on `audit/p00-windows-baseline` at
`0d2bd68`, with two modified voice tests (+23/-12) and untracked PRD/roadmap;
those paths were not treated as P11 or modified.

The first snapshot had no P11 changes; the patch arrived before this resumed
review. The preliminary missing-submission finding is superseded by this report.

## Findings (Blocker / High / Medium / Low)

No Blocker is asserted. Findings below are observed behavior or direct contract
mismatches, not hypothetical tool-policy bypasses.

### High H1 - Failed/uncertain reconciliation is presented as success

`asher/ui/companion_adapter.py:718` (`reconcile_project`) catches every exception
and returns None. `asher/ui/views/tasks_view.py:473` (`_on_reconcile_run`) ignores
the result and unconditionally displays `Reconciled run ...`.

Reproduced with the real facade method and an underlying companion raising
`PermissionError('expired session')`: UI displayed `Reconciled run run-1.`.
Even a normal supervisor response can have `observed_status='unknown'` and
`resubmitted=False`; that is not a completed reconciliation.

Expected: denied, failed and unknown states remain explicit. Minimal fix:
propagate exceptions/typed errors, inspect observed_status and next_action, and
render the actual observation. Test expired session, provider exception, unknown
and successfully observed states through the real facade and workbench.

### Medium M1 - Provider readiness and verified-test counts use invented schemas

`asher/ui/views/tasks_view.py:395` (`_on_probe_providers`) reads `available`, but
`ProjectSupervisor.capabilities()` serializes `AgentCapabilities`, whose fields
include live/submit/status/version/reason and **no available**. Feeding
`asdict(AgentCapabilities(provider='codex', live=True))` produced
`CODEX: NOT CONFIGURED`. Missing mock data defaults to READY, including after a
facade probe failure is suppressed to an empty dictionary.

`tasks_view.py:364` reads `report.tests_passed`, but actual supervisor reports use
`report.tests`, each with passed/exit_code/test_count. A verified report containing
one successful seven-test check displayed `Tests verified: 0`.

Expected: faithfully map the existing contracts and unknown/unsupported reason.
Minimal fix: adapt actual dataclass/report fields; derive counts only from
verified evidence. Replace test fixtures using available/tests_passed with real
serialized capabilities and real ProjectStore report shapes, including denials.

### Medium M2 - Overlay voice trigger does nothing in push-to-talk mode

`asher/ui/compact_overlay.py:363` (`_on_mic_clicked`) only calls
`activate_voice_action`; `window.py:317` performs work only in hands-free mode.
The new mic button has no pressed/released connections to begin/end_voice_action.

With a real AsherMainWindow in push_to_talk mode, emitting the overlay mic's
pressed/released signals and clicking it produced **zero** start/end PTT calls.
Expected: hold/release operates PTT, with release/cancel on lost focus/hide/stop.
Minimal fix: reuse the existing press/release path and add mode-specific tests,
including stop denial and release after focus loss. Do not implement a second
voice execution path.

### Medium M3 - Overlay ignores low-resource mode and displays stale scope

`compact_overlay.py:160` constructs/prewarms WebGL whenever available;
`window.py:238` does not apply current rendering settings. With
`DesktopController.update_settings(low_resource_mode=True)`, the main studio
orb had `_low_resource=True`, while the overlay host had `_low_resource=False`.

Scope is copied only when toggling the overlay. After selecting alpha and
refreshing status, the visible overlay still displayed `Scope: global`.
This is a misleading privacy/context label; no cross-project store bypass was
observed. Expected: current scope and resource policy across views. Minimal fix:
apply low-resource settings before prewarm, propagate later settings/scope
changes, and cover both initial and already-open overlay cases.

### Medium M4 - Benchmark does not substantiate executing visuals or frame rate

`scripts/p11_ux_benchmark.py:61` measures five synchronous QWidget.render calls
without advancing an animation/event-loop interval. Lines 123/138/153/170 label
their reciprocal calculated_fps (up to 2381), which is not observed display FPS,
WebGL frame delivery or UI heartbeat. Chromium subprocess memory is not included
in the single-process working-set value.

Independently compared all three screenshot pairs: home_standby and
home_executing are **byte-identical**. Viewed the 1280x720 executing capture:
its header reads STANDBY. Viewed the compact capture: the orb area is blank and
the awaiting-confirmation chip overlaps the brand. Thus these captures do not
verify the claimed state transition or 3D orb. This does not prove a physical-GPU
failure. Handoff's blanket `Implemented, verified` wording exceeds the evidence.

Minimal fix: label QWidget raster-paint timings accurately; mark renderer/FPS
and GPU-process memory unmeasured unless independently instrumented. Await
canonical state propagation and renderer readiness, fail empty/incorrect
captures, review actual screenshots/DPI, and preserve reproducible evidence.
Use fixture states explicitly; do not claim synthetic state as live action proof.
Remove the hard-coded D:\VOICE AI-P11 output root so a fresh clone is repeatable.

### Medium M5 - Untrusted overlay replies are interpreted as rich text

`compact_overlay.py:184,328` creates a default AutoText QLabel and passes model
reply/status strings directly to setText. Probe: show_reply('<b>APPROVED</b>')
left the label in `TextFormat.AutoText` with that markup. Qt interprets this as
rich text rather than literal content, unlike the escaped existing web renderer.

Expected: replies cannot introduce presentation markup or local-image resources.
Minimal fix: set Qt.PlainText for untrusted reply/status/detail labels, or use an
explicitly escaped supported renderer. Add HTML/image/link payload tests. No
JavaScript execution or network exfiltration was demonstrated; this finding is
about the new native rich-text boundary, not browser XSS.

## Behavior trace and checks that remain sound

- Overlay text -> main submit_text_from -> FunctionWorker -> existing desktop
  controller/session/AgentLoop/registry/policy. No second tool executor or new
  arbitrary WebChannel endpoint was added. Existing stop/session policy remains.
- Loop state -> Qt state bridge -> PresentationMixin request-current filter ->
  main/overlay. Audio uses the existing scalar microphone poll; shader profiles
  now distinguish states. Shader source assertions are not live visual proof.
- Workbench scope/outcome proposal -> facade -> authenticated CompanionController
  -> existing project store/draft verification and sensitive approval path.
  The new tests do not exercise a real pending outcome proposal/denial.
- Existing web assets/navigation remain allowlisted. Markdown escapes content
  before formatting and orb JS labels use textContent. Negative boundary tests
  reran. No new secret transport/dependency or branded asset was introduced;
  existing license notices remain. This is not a comprehensive secret scan.
- Existing renderer-failure fallback, reduced-motion signal and hidden-render
  tests pass. Overlay fallback selection/resource propagation needs M3. A new
  overlay lifecycle should be checked interactively before claiming weak-GPU
  or reduced-motion acceptance.
- Commands and provider probes use workers. Task/report refresh still performs
  synchronous local reads on the GUI thread. No measured freeze was observed;
  responsiveness under contention remains unmeasured, not a separate defect.

## Independent verification

Commands from D:\VOICE AI-P11, existing Windows environment. Local full outputs
and the reviewer reproduction script are in ignored logs/p11-review/.

| Command | Actual exit/result |
| --- | --- |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` (earlier baseline) | 0; 667 tests, 199.240 s + voice smoke; does not verify staged P11 |
| `$env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -B -m unittest tests.test_p11_ux tests.test_web_orb tests.test_orb_widget tests.test_web_chat tests.test_web_chat_renderer tests.test_ui_adapter tests.test_ui_consolidation tests.test_tools_safety -v` | 0; 96 tests, 7.543 s; focused-patch.txt |
| `$env:PYTHONPATH=(Get-Location).Path; .\.venv\Scripts\python.exe -B logs/p11-review/probe_patch.py` | 0; output reproduced H1/M1/M2/M3/M4/M5, probe-patch.txt |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` (staged P11) | 0; 682 tests, 221.798 s + passing offline voice smoke; full-patch.txt |
| `git diff --cached --check` | 1; three trailing-space Markdown lines in handoff; no source rewrite made |

Focused tests include denied/stopped submissions, unknown controller status,
untrusted assets/navigation, payload bounds/escaping, renderer fallback and tool
policy denials. Their passing status does not invalidate the independent probes.
No test was weakened. Physical microphone, Windows Hello, weak GPU, 100-200% DPI,
screen reader/keyboard acceptance, real animation FPS/heartbeat and soak are
**NOT RUN** by the reviewer. Existing offscreen screenshots are not those gates.

## Narrow fix prompt for original implementer

> Review FAIL for staged P11 tree 1c683e97e7653c5cddfad3f9106b960c34013d7b.
> Fix only H1 and M1-M5 above: preserve errors/unknown reconciliation; consume
> actual AgentCapabilities and report.tests contracts; wire overlay PTT hold/
> release/cancel; propagate low-resource settings and live scope; force untrusted
> native labels to plain text; correct benchmark labels/state readiness and
> handoff claims. Reproduce the exact failures above with deterministic negative
> tests through the real adapter methods, then run focused and full suites.
> Preserve policy, strong authentication, cancellation, existing owner staging,
> all unrelated work and dependencies. Do not substitute mocks for live gates.
> Provide a concrete revision for independent rerun; do not add unrelated UX.

The original Antigravity session is not addressable by an installed tool here.
This is a ready-to-forward prompt, not a claim of delivery. No fixes have been
applied, so no post-fix approval/retest is claimed. Re-review once supplied.
