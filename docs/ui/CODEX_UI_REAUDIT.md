# Independent correction re-review — 4b1f745

**Verdict: FAIL — IMPORTANT VISUAL OR FUNCTIONAL PROBLEMS REMAIN**

Reviewed 2026-11-13 on the same Windows PC as the [original audit](CODEX_UI_AUDIT.md). Target: `D:\VOICE AI-CINEMATIC`, branch `feature/cinematic-ui-reconstruction`, **`4b1f745a606b1c6e0e89404914b903d5648e33ab`**. Baseline reviewed previously: `5dade23da6f4f00d5a6a4a40d86daa88980ca285`.

The correction commit changes 32 paths, including 11 production Python/JS/HTML files, a capture script, one new test module, documentation, and image/evidence files. Many added paths are the previous audit's documents/evidence, not new implementation. The worktree was clean at re-review start. No production source was changed in this review; no commit, push, reset or merge was performed. Only this report, a historical-audit link and new review evidence were added. Audit helpers/logs remain ignored under `logs/ui-rereview/`.

## What actually improved

* A slow GPU query now runs off the GUI thread. With a controlled 250 ms delay, the 20 ms heartbeat's largest gap was **20.77 ms**, versus **255.13 ms** in the original audit. The worker reported it was not executing on the Qt GUI thread.
* Failed RAM/CPU/GPU queries returned **None/unknown**, rather than fabricated 45/12/0 values. CPU sampling is instance-bound.
* Manual immersive selection survives idle status refreshes. F11 can now enter companion mode from workspace in a production-window fixture.
* Pause routes to `pause_current_task`, rather than cancellation. The live `CompanionDesktopController` already provides `pause_task`, backed by existing session-checked `pause_job`. This is a source/dispatch correction; a real active-job pause/resume was not run.
* Settings/navigation callbacks and some accessibility/reduced-motion wiring were added. Staged default task/dialogue/agent markup was removed. Empty speech updates now clear previous content.
* Reported renderer failure stops the telemetry poller. Postprocessing cleanup now calls owned pass disposal, although a duplicate-disposal issue remains.

Those improvements do **not** establish that all 12 acceptance items are closed.

## Remaining findings, ordered by severity

### R1 — HIGH / release blocker — New bridge-name mismatch prevents cinematic startup

**Files:** `asher/ui/web_orb/bridge.js:480–484`; `asher/ui/web_orb_widget.py:476`; `connectBridge` / `WebOrbBridge.rendererReady`.

Python still registers the presentation object as **`asherBridge`**. The new JS startup looks for **`ch.objects.bridge`**. Consequently `connectBridge` never executes, `rendererReady` is never sent, state/audio/activity signals are not connected, and the WebEngine view is never selected over the startup surface.

**Observed on unmodified production component:** after **88.03 seconds**, Python `uses_webgl=false`, JS `_bridge=false`, `_asherHud=true`, renderer `active=false`, and the hidden browser viewport was 0×0. The actual visible window remained black: [independent capture](audit-evidence/rereview-4b1f745/unmodified-startup.jpg). Three.js construction succeeding inside a hidden page does not make the cinematic UI usable.

**Isolation only:** a separate test process registered an additional Python object name `bridge` before reloading. With that **explicit diagnostic alias**, readiness became true by the 2 s observation. This demonstrates the mismatch's effect; it is not a production fix or successful unmodified-app acceptance. No alias was added to source or the real application's channel.

**Minimal correction:** use the same canonical registered name on both ends; explicitly report a missing bridge and select bounded native fallback instead of waiting indefinitely. Add a real QtWebEngine startup handshake test that observes readiness and the selected view without manually calling `_activate_webgl` or registering a test alias.

### R2 — HIGH — New agent/activity HTML injection executes JavaScript

**Files:** `asher/ui/web_orb/bridge.js:19–21,223–255`, `updateOrchestrationUI`, `updateActivityUI`.

Both new functions interpolate `safeText(...)` into `row.innerHTML`. `safeText` only removes control characters and truncates; it does not HTML-escape. The page CSP permits inline handlers.

**Controlled reproduction:** send synthetic agent name `<img src=x onerror="window.x=1">` and activity title `<img src=x onerror="window.y=1">` through the real `push_orchestration` / `push_recent_activity` signals. In the **unmodified component**, both browser globals became **1** and injected image-handler elements existed. This also worked while the canvas remained hidden because of R1. Payloads only set local diagnostic markers; no credentials, external network transmission, microphone or tool operation was used.

This proves execution in the privileged local HUD page. It does **not** prove that controller approvals or authentication were bypassed. Production agent/activity producers are still missing, which limits the current natural input path; it does not make these newly connected renderers safe for the intended future feeds.

**Minimal correction:** create DOM structure from trusted static templates and assign every data field with `textContent`; never interpolate agent/activity strings into HTML. Add actual browser tests with markup in every displayed field, verifying literal text, zero injected elements and no marker execution.

### R3 — HIGH — Runtime status still invents model readiness and mishandles canonical outcomes

**Files:** `asher/ui/views/companion_view.py:330–360`; `asher/ui/privacy.py:17–27`; `asher/ui/web_orb/bridge.js:164–211`; `asher/types.py:38–45`.

Changing initial markup did not fix the producers:

* Local engine is set to **Online whenever emergency stop is off**, without a model/service readiness observation.
* Cloud becomes **Connected** merely when the privacy label contains `CLOUD` or offline mode is false. The existing legitimate badge **“Local reasoning only · cloud configured”** therefore produces Connected while reasoning is explicitly offline-only. Configuration is not a successful connection or inference.
* Windows is always Ready and supervisor always Idle. No live orchestration/recent-activity producer calls were found beyond the emitter definitions.
* Step completion counts only `status == 'done'`; canonical `verified` is ignored. The renderer styles only done/running, collapsing failed, paused, cancelled, waiting_owner and dispatched_unverified into undifferentiated rows. It renders cumulative `live_steps()` as “Task Execution” without establishing an active job/request identity.

**Fixture proof:** offline-only, cloud configured, owner session inactive, LOCKED status produced Local Online / Cloud Connected / Windows Ready / Supervisor Idle. A `verified` plus `failed` step pair produced progress 0. See [negative results](audit-evidence/rereview-4b1f745/negative-results.json). The cloud test used the real `privacy_snapshot` label, not an invented badge.

**Minimal correction:** derive badges from explicit provider capabilities/readiness/last result and policy; distinguish configured, permitted, unavailable, dispatched and verified. Use canonical request/job/outcome data for active steps; retain explicit failure/waiting/partial states and do not infer completion from dispatch or historical rows.

### R4 — HIGH — 3D audio/state correction is incomplete; flashing effects remain

**Files:** `asher/ui/web_orb/orb.js:40–44,94–102`; `asher/ui/web_orb/ultron_exact/orbScene.js:88–94,1066–1090,1199–1203`; `bridge.js:updateAssistantStateUI`.

The new scene `setAudioLevel` only assigns `liveAudioLevel`; **no rendering calculation reads it**. Forwarding a scalar through one more setter does not modulate particle expansion/energy flow as the revised documentation claims. The speech-wave DOM does receive a scalar, which is a narrower improvement. Real TTS playback reactivity was not verified.

Working/executing still maps to thinking; error/paused/stopped/locked map to idle. With the diagnostic alias, setting the actual component's Python state to ERROR produced JS state error but **phase idle**, with no distinct error animation. The callback hides its annotation for those states rather than displaying an explicit status.

The shader's deliberately oscillating flicker, dramatic core brightness/opacity surges, bloom pulse and thinking-panel random flicker remain. `preserveDrawingBuffer:true` also remains. Thus the cursor-related complaint has **not** been demonstrated fixed. The exact cursor-triggered whole-window cause was not isolated; these retained effects and the previous performance measurement must not be conflated with a proven mouse/compositor root cause.

**Minimal correction:** consume measured mic/playback envelopes in the intended visuals, distinguish canonical states visibly/accessibly, and stabilize deliberate flashes within the approved design. Independently reproduce hover/drag versus stationary-pointer behavior after R1 is fixed; measure frame times rather than claiming a guaranteed FPS.

### R5 — MEDIUM — Exit behavior and several controls still disagree with the completion claims

**Files:** `asher/ui/window.py:246–262`; `asher/ui/views/companion_presentation.py:49–78`; `asher/ui/web_orb/index.html:1154,1457,1479,1485`; `bridge.js:wireHudControls`.

One ESC from fullscreen leaves a **windowed companion**, not workspace; the second ESC returns to workspace. F11 similarly toggles fullscreen once already in companion. The revised document promises ESC or F11 returns to workspace. The new tests only check ESC after explicitly leaving fullscreen first, so they miss this mismatch.

Pause no longer cancels, but the fallback/demo `DesktopController` lacks `pause_task` and the window silently returns None. Missing/denied pause should be disabled or reported. Notifications, Audio Wave and AI Capabilities remain enabled-looking buttons with no handler, despite the commit's “disable unsupported buttons” claim. Existing policy-checked live pause is not a missing API; it simply was not independently exercised on an active job here.

**Minimal correction:** implement/document one coherent return contract, surface unsupported/denied control outcomes, and disable or wire every visible control. Test actual durable pause/resume and both first/second key presses.

### R6 — MEDIUM — Raw rejected action names can still leak into logs

**File:** `asher/ui/hud_telemetry.py:194–196`.

Normal payload logging was corrected. However the rejection warning logs the first 32 characters of an untrusted action string. A synthetic action name `password=synthetic-only` appeared verbatim in an in-memory log capture. No real secret was used. Bound length is not redaction.

**Minimal correction:** log a constant rejection reason or apply the existing redactor to all untrusted fields, including action names, client version and exception messages. Test malformed/secret-like action names as well as payloads.

### R7 — MEDIUM — Cleanup improved but is not exactly-once

**File:** `asher/ui/web_orb/ultron_exact/orbScene.js:1225–1236`.

The code calls `bloom.dispose()` explicitly, then iterates `composer.passes` (which contains the same bloom instance) and calls its disposal again. The clock interval is still not stored/cleared by `shutdown`. No sustained GPU leak or double-disposal crash was measured; this is an observed ownership gap in source, not a fabricated soak result.

**Minimal correction:** dispose each owned pass once, keep interval/listener handles and make repeated shutdown idempotent. Verify with disposal instrumentation and a bounded repeated-create/close resource test.

### R8 — MEDIUM — Completion document and screenshot are not acceptance evidence

**Files:** `docs/ui/ASHER_VISUAL_RECONSTRUCTION.md`; `scripts/capture_cinematic_hud.py`; `docs/ui/screenshots/asher_command_center_cinematic.png`.

The revised document still says **“Completed, Hardened & Verified”**, claims particle/energy audio modulation and all corrections completed, and describes unsupported return behavior. The replacement **`asher_command_center_cinematic.png` was independently opened: it is an Antigravity IDE/chat screenshot, not ASHER's command center**. This appears consistent with an occluded/incorrect-window capture; intent is not inferred. It cannot establish orb fidelity or runtime success. The source script now separates its optional speaking fixture, which is a useful labeling correction.

The 18 new tests contain several useful dispatch/markup checks, but most visual/JS checks search for source strings. They do not test the registered object names, actual browser injection, audio consumption, real fullscreen return or provider readiness. Green tests therefore do not override the runtime failures above.

**Minimal correction:** replace the incorrect asset with a verified target-window capture after startup works, label every fixture, correct the completion claims and add behavior tests for these reproductions.

## Original correction-list disposition

| Original item | Independent result at this commit |
|---|---|
| UI-01 truthful HUD | **PARTIAL / FAIL remaining:** default fake task/agent/dialogue removed; runtime provider facts/outcome mapping still wrong; real agent/activity producers missing |
| UI-02 manual mode | **PARTIAL:** persistence/F11 entry fixture passes; first ESC/F11 return contract still differs; real cinematic startup blocked |
| UI-03 controls | **PARTIAL:** cancellation misbinding fixed; live pause route exists; silent unsupported operations and enabled no-op buttons remain |
| UI-04 reference fidelity | **BLOCKED:** source tubes/pedestal changed, but unmodified cinematic renderer never becomes visible; no new visual acceptance credited |
| UI-05 telemetry | **CORE FIX VERIFIED:** unavailable values and off-thread slow query confirmed; complete stale-result/shutdown lifecycle not established |
| UI-06 state/audio | **PARTIAL / FAIL remaining:** DOM audio handling added; 3D scalar unused and state collapse remains |
| UI-07 hidden/fallback polling | **PARTIAL:** fallback stops collector in fixtures; suspension hooks added; new startup blocker prevents normal end-to-end rendering acceptance |
| UI-08 bridge logging | **PARTIAL:** whitelist/payload limit/raw payload logging improved; rejected action name still logged verbatim |
| UI-09 accessibility/DPI | **PARTIAL:** semantics/reduced-motion CSS/clamp added; full keyboard/DPI/screen-reader matrix unrun; production view blocked |
| UI-10 context failure | **CONDITIONAL PASS:** with diagnostic alias, context loss selected fallback; explicit context restoration did not automatically reselect WebGL. Production handshake must work first |
| UI-11 disposal | **PARTIAL:** missing pass cleanup addressed, bloom disposed twice; repeated resource acceptance unrun |
| UI-12 evidence/tests | **FAIL remaining:** new tests pass but miss observed regressions; completion claims and screenshot remain inaccurate |

Male/female assets and their default image/opt-in procedural 3D behavior were not changed by this correction commit; prior limitations stand. Speaker authentication remains deferred and is not a defect.

## Executed commands and proof

All commands below used the existing environment from `D:\VOICE AI-CINEMATIC`. Audit probes are isolated developer fixtures, not real voice/task workflows. Probe exit 0 means observations completed; it does not mean their acceptance findings passed.

| Command | Result |
|---|---|
| `git status --short`; `git branch --show-current`; `git rev-parse HEAD`; `git diff --stat`; `git diff 5dade23 HEAD --stat` | Initial clean tree, branch/commit above; 32 paths changed relative to prior audit |
| `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` | **Exit 0; 716 tests in 122.845 s, OK; offline voice smoke and syntax/import checks passed** |
| `.\.venv\Scripts\python.exe -B -m unittest -v tests.test_cinematic_corrections tests.test_companion_mode tests.test_web_orb tests.test_home_companion` | **Exit 0; 66 tests in 4.185 s, OK**; subset of the full 716 |
| `.\.venv\Scripts\python.exe -B logs/ui-rereview/negative_probes.py` | **Exit 0**; metrics/heartbeat/manual-mode/status/logging fixtures; JSON linked below |
| `.\.venv\Scripts\python.exe -B logs/ui-rereview/browser_probes.py` | **Exit 0**; unmodified startup stayed unready. Initial SVG marker payload was truncated and not credited as an execution proof |
| `.\.venv\Scripts\python.exe -B logs/ui-rereview/browser_probes.py --hold` | Launch command 0; app completion exit not captured. Corrected shorter image payloads executed both markers in the unmodified page; startup remained unready through 88.03 s |
| `.\.venv\Scripts\python.exe -B logs/ui-rereview/browser_probes.py --diagnostic-alias` | **Exit 0**; test-only alias isolated startup failure, both markers executed, ERROR mapped idle, context loss/restore checked |
| `.\.venv\Scripts\python.exe -B main.py --ui --runtime-dir logs/ui-rereview/runtime` | Actual app launched in dry-run with voice preload off and no cloud credential supplied. GUI window was minimized/in use during observation; no authentication or live voice actions were attempted |

The first full/focused runs produced OK output but the initial `Start-Process.WaitForExit()` wrapper did not return a usable ExitCode property. They were repeated with `Start-Process -Wait -PassThru` solely to resolve that missing exit evidence; the confirmed results above are used. Both confirmed suites emitted `Release of profile requested but WebEnginePage still not deleted. Expect troubles !`; this warning is not treated as proof of a measured leak. No dependency reinstall occurred.

A separate worker stop/restart experiment returned no callbacks and was **inconclusive**; it is not credited as a pass or a confirmed stale-result defect. A real active-job pause, speech playback, microphone/wake/barge-in, clean GPU/frame benchmark, owner DPI matrix, shader compiler fault and long soak were **NOT RUN**. No performance improvement or visual-fidelity pass is inferred from inactive rendering.

### Selected evidence

* [Unmodified black startup window](audit-evidence/rereview-4b1f745/unmodified-startup.jpg)
* [Browser observations: unmodified versus explicit diagnostic alias](audit-evidence/rereview-4b1f745/browser-results.json)
* [Negative/positive fixture results](audit-evidence/rereview-4b1f745/negative-results.json)
* [Confirmed test output excerpts](audit-evidence/rereview-4b1f745/test-output.txt)

Raw logs/helpers are under ignored `logs/ui-rereview/`. In particular, the diagnostic alias is **not** in production. Screenshots are not generated replacements for the owner-approved reference.

## Narrow follow-up for the original implementer

> On `feature/cinematic-ui-reconstruction` at `4b1f745`, independently reproduce R1–R8 in `CODEX_UI_REAUDIT.md`. First repair the canonical `asherBridge` handshake and add a real QtWebEngine readiness test. Replace agent/activity `innerHTML` data interpolation with text nodes and add the two local marker injection fixtures. Derive provider/task statuses from canonical evidence/policy, consume the 3D audio scalar, and preserve distinct error/paused/working states. Correct ESC/F11/control availability and rejected-action logging. Dispose each pass once. Replace the non-ASHER screenshot and revise unsupported completion claims. Keep policy/authentication and the approved design unchanged. Run the focused suites and full Windows runner, then supply real startup/status/error screenshots and exact exits for independent re-review. Do not claim physical audio/performance gates that were not run.

This is a review handoff, not permission to bypass policy or automatically rewrite production. The interface is **not ready for owner visual acceptance at this commit**.
