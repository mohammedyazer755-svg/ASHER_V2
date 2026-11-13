# Cinematic UI correction recommendations

Audit target: `feature/cinematic-ui-reconstruction` at `5dade23da6f4f00d5a6a4a40d86daa88980ca285`. **Recommendations only; no implementation fixes were applied.** IDs match [the audit](CODEX_UI_AUDIT.md). Preserve Qt/Three.js, controller policy, confirmations and the chosen approved design. No CRITICAL exploit was established; HIGH items block owner acceptance.

## UI-01 — HIGH — Replace fabricated production HUD facts

**Reproduce:** Construct the production orb with its default standby/zero-audio state and no task. It displays models Online, voice Active, a UI Revamp job at 72%, Codex Running, Antigravity Queued, checked activity and Listening/Speaking. Stop/unavailable local Ollama is unnecessary to see the defect; the audit also observed its API unreachable. Send an empty overlay and the staged speech remains.

**Files:** `web_orb/index.html:1190–1524`; `web_orb/bridge.js:128–174,232–238`; `hud_telemetry.py:185–204`; `views/companion_view.py:182` (all relative to `asher/ui/`).

**Correction:** Initialize production to unknown/unavailable/idle/no task. Subscribe to canonical job/project/provider/voice/agent evidence and render step/outcome semantics. Never infer goal verification from dispatch. Clear stale/empty speech and disconnected data. Label any optional demo explicitly and keep it off by default. Restore truthful provider/privacy visibility.

**Acceptance:** With zero jobs/agents and cloud disabled, no active/completed claims appear. Disconnected model, waiting owner, denied, failed, cancelled and partial evidence fixtures display their actual status. Task steps/progress come from measured events or remain indeterminate. Add tests covering the real HTML/bridge binding, not just Python signal definitions.

## UI-02 — HIGH — Make manual immersive entry persistent and documented

**Reproduce:** Mic off → click COMMAND CENTER → next 500 ms status refresh restores workspace. `_set_companion_mode(True)` followed by `_refresh_status` reproduces deterministically. F11 in workspace returns False. ESC while companion is active calls the resizable-companion path rather than selecting workspace.

**Files:** `views/workspace.py:154`; `views/companion_presentation.py:11,42,60,71`; `window.py:105`; `docs/ui/ASHER_VISUAL_RECONSTRUCTION.md:115`.

**Correction:** Represent explicit user-selected immersive presentation separately from auto voice presentation; keep canonical task/session state unchanged. Specify ESC/F11 behavior consistently. Implement the documented voice entry through existing intent/policy interfaces, or remove that unsupported instruction.

**Acceptance:** Manual entry with mic off survives multiple status ticks; ESC returns to the intended workspace; F11 matches its tooltip/docs; repeated entry/exit preserves active task and confirmation state without unexpected focus stealing. Test both manual and voice-follow modes, including locked/stopped states.

## UI-03 — HIGH — Correct Pause and wire or disable controls

**Reproduce:** Invoke registered `pause_task`; it calls cancellation. HUD Settings and nav emit actions absent from the handler registry; nav only changes its CSS selection. Notifications/Audio Wave/Display Mode/AI Capabilities have no demonstrated listener.

**Files:** `views/companion_view.py:100–128`; `window.py:246`; `web_orb/bridge.js:177–202`; `web_orb/index.html:1109,1131,1481–1509`.

**Correction:** Bind Pause to the existing durable pause operation when supported, otherwise disable/relabel it accurately. Wire navigation/settings to existing views; disable unsupported buttons with a reason. Keep emergency stop connected to its current policy/controller path.

**Acceptance:** Each enabled action has a deterministic dispatch test and observable result. Pause leaves a resumable job, cancellation cancels, emergency stop stops. Keyboard and pointer produce equivalent behavior; no silent no-op selected nav state.

## UI-04 — HIGH — Correct reference framing, energy balance and visual hierarchy

**Reproduce:** Compare [the independently rendered orb](audit-evidence/idle-orb-maximized-125pct.jpg) with the owner's supplied image. Observe the tall wire lattice, thin orange paths, white core hotspots, displaced platform and flatter panel framing.

**Files:** `web_orb/index.html` layout/card/environment CSS; `web_orb/ultron_exact/orbScene.js:29,43–87,177,194,808–961,1147`; `web_orb/orb.js:26`.

**Correction:** Tune the existing camera/center-region framing, strand density, particle structure, color grading, bloom and pedestal placement toward the supplied reference. Preserve the approved panel composition. Do not substitute a new reference or redesign the app.

**Acceptance:** At 1280×720, 1920×1080 and 2560×1440, orb and emitter fit their intended region, gold/blue energy remains legible without white clipping, panels and speech do not overlap important geometry, and the owner reviews real screenshots. Record any deliberate reference deviations. No pixel-perfect claim without supporting comparison.

## UI-05 — HIGH — Move GPU polling off Qt and report unavailable metrics

**Reproduce:** Delay `get_windows_gpu_percent` by 250 ms. `HudTelemetryPoller` shares the QApplication thread; the audit measured a 255.13 ms heartbeat gap. Mock failed RAM/CPU APIs/missing nvidia-smi: values are 45/12/0 rather than unknown. The histogram repeats a fixed array.

**Files:** `hud_telemetry.py:66–139,175–183,211–234`; `web_orb/bridge.js` telemetry update path.

**Correction:** Use a bounded worker/asynchronous collection path with cancellation and stale-result rejection, publish safely onto Qt, and distinguish available/unknown/stale/error. Build history from real samples or label decoration. Avoid shared module CPU baselines across instances.

**Acceptance:** A slow/missing collector does not block a 20 ms heartbeat for its duration; shutdown stays bounded; UI shows unavailable/stale instead of invented utilization. Negative tests cover missing tools, timeout, parse error and unsupported GPU.

## UI-06 — HIGH — Render truthful state and actual audio envelopes

**Reproduce:** Inspect `orb.js:40`: executing becomes thinking; error/paused/locked become idle. `setAudioLevel` stores but never applies the scalar. In a standby component, visible Listening/Speaking and CSS waves continue.

**Files:** `web_orb/orb.js:40–44,47–105`; `web_orb/bridge.js:225`; `web_orb/index.html:1308,1524`; `views/presentation.py:101–137`; `views/companion_view.py:134–135`.

**Correction:** Keep the existing authoritative event path, add clear working/paused/error/stopped presentations and accessible text, and drive audio-reactive elements from measured mic/playback envelopes. Label optional decorative state-gated motion as such. Do not synthesize activity to prove integration.

**Acceptance:** An event/visual state matrix covers idle/listening/thinking/speaking/working/paused/error/cancelled. Stale request events cannot update the current task. Mic off/quiet/TTS stop yields appropriate level behavior; real speech/barge-in is owner-tested separately. No decorative labels contradict the state.

## UI-07 — MEDIUM — Suspend telemetry when hidden or fallen back

**Reproduce:** Hide the orb by changing tabs or minimizing; debug animation becomes inactive but `_hud_poller._timer.isActive()` remains true. Trigger renderer error: timer remains active behind native fallback.

**Files:** `web_orb_widget.py:500–542,684–716`.

**Correction:** Couple poller lifetime to visibility/resource mode or to a deliberate shared telemetry service, with stopped hidden consumers. Cancel in-flight collection and ignore late results. Do not create repeated pollers during restore.

**Acceptance:** Hidden/minimized/fallback/shutdown states stop per-view polling; restore creates exactly one collector and one render loop. Test repeated hide/show/error cycles.

## UI-08 — MEDIUM — Redact and bound HUD action logging

**Reproduce:** Call `AsherHudBridge.hudAction('unknown_action', 'password=synthetic-audit-only')` with an in-memory log handler. The complete synthetic payload is logged before handler lookup. No actual credential was used.

**Files:** `hud_telemetry.py:168–177`.

**Correction:** Validate action names and bounded structured payloads, reject unknown operations, and use existing redaction/minimal event logging. Keep authentication and tool permissions in the existing controller path.

**Acceptance:** Secret-like/newline/oversized payload fixtures never reach logs verbatim; unknown actions do not dispatch. Valid bounded UI actions still work. This is not a request to weaken confirmations.

## UI-09 — MEDIUM — Fix HUD keyboard, reduced-motion and small viewport behavior

**Reproduce:** At 1274×730 CSS pixels and DPR 1.25, bottom controls clip. Nav items are divs without tabindex/roles; CSS wave/ECG loops have no reduced-motion binding. Hidden real state text is unavailable as visible status.

**Files:** `web_orb/index.html:126–142,384,584,910,1050,1131–1149`; `views/companion_view.py:134`.

**Correction:** Use keyboard-operable semantic controls, visible focus, responsive row/column sizing, readable text and a shared reduced-motion rule for every visual layer. Keep emergency stop and owner confirmations accessible at all sizes.

**Acceptance:** Keyboard-only navigation and screen reader checks pass; stop never clips at target resolutions/scales; reduced motion stops decorative CSS as well as WebGL movement. Retest at 100/125/150/200% and with long status/error text.

## UI-10 — MEDIUM — Observe WebGL context failure, not just reported JS errors

**Reproduce:** Use `WEBGL_lose_context` in an isolated production-component fixture. At 10 s, browser `isContextLost()` was true while host `uses_webgl` remained true/error empty. Explicit restoration recovered. Direct `bridge.rendererError` selected fallback successfully.

**Files:** `web_orb/ultron_exact/orbScene.js` renderer lifecycle; `web_orb/bridge.js:23–35`; `web_orb_widget.py:489–542`.

**Correction:** Observe context loss/restoration and relevant shader/runtime errors, report unavailable rendering and select/retain safe fallback while recovering in a bounded way. Do not restart arbitrary assistant actions.

**Acceptance:** Context-loss fixture immediately exposes truthful error/fallback state, restore recovers once with preserved task state, and permanent failure leaves functional text/stop controls. Add a controlled shader failure test; it was not run in this audit.

## UI-11 — MEDIUM — Dispose owned postprocessing resources explicitly

**Reproduce:** Source trace: scene disposal calls `composer.dispose`, but bundled composer disposal only releases two main targets and copy pass; bloom has its own additional target/material disposal method that is never called. No extended leak measurement was made.

**Files:** `web_orb/ultron_exact/orbScene.js:1172–1190`; `vendor/three/addons/postprocessing/EffectComposer.js:354`; `UnrealBloomPass.js:210` (vendor paths under `web_orb/`).

**Correction:** Dispose owned passes/materials/render targets once, disconnect observers/listeners, clear the clock interval and cancel both RAF owners. Preserve shared-resource ownership correctly.

**Acceptance:** Repeated create/dispose cycles call owned cleanup exactly once; instrument GPU/renderer resource counts and run a bounded memory soak. Do not assert a leak is fixed solely from calling renderer.dispose.

## UI-12 — MEDIUM — Correct completion claims and add missing coverage

**Reproduce:** Implementation document calls GPU queries nonblocking and documents unsupported entry paths. Capture script replaces status with a staged speaking snapshot. Cinematic commit changes zero tests. Debug metadata still identifies an exact unchanged reference renderer despite new gold effects.

**Files:** `docs/ui/ASHER_VISUAL_RECONSTRUCTION.md`; `scripts/capture_cinematic_hud.py:23–44`; `web_orb/orb.js:154–158`; `tests/test_web_orb.py`; `tests/test_companion_mode.py`.

**Correction:** Label staged screenshots/fixture tests, correct unsupported instructions and renderer identity, and publish actual executed versus unrun acceptance. Add regression tests for UI-01/02/03/05/07/08/09/10. Preserve the current passing suite rather than treating old constant checks as visual proof.

**Acceptance:** Documentation matches actual entry/status/telemetry behavior; tests fail on this audited implementation for the demonstrated defects and pass after scoped corrections; an independent rerun and owner visual/hardware acceptance are recorded.

## Additional completion gates

* **Companion modes — PARTIAL, inherited:** default male/female are flat images; explicit `ASHER_CHARACTER_RENDERER=vrm` successfully renders procedural 3D. Optional VRM files are absent. If owner acceptance requires the default modes to be 3D, deliver/review that path and approved assets explicitly; do not label image fallback as 3D or claim imported VRMs exist. Verify actual TTS animation, switching, asset failure and cleanup.
* **Performance — acceptance unresolved:** reproduce the short-run concern under an isolated profile, measure actual draw/GPU frame times and audio/AI contention, set budgets, and evaluate adaptive quality/native fallback. The measured ~20 Hz RAF proxy and 1.6 GiB private process-family memory do not establish smoothness or an 8-hour resource profile.
* **Live regression gates:** real owner microphone/wake/ASR/TTS/barge-in, local/cloud reasoning as configured, task/confirmation preservation, safe fixture file/browser/Windows actions and permission prompts remain owner-run. Speaker authentication remains deferred.

Implement these only in a separately authorized correction task; this audit did not alter production behavior.
