# Independent cinematic UI reconstruction audit

> **Follow-up:** Corrections at `4b1f745` were independently re-reviewed on 2026-11-13. See [CODEX_UI_REAUDIT.md](CODEX_UI_REAUDIT.md) for the latest findings and 716-test result. The original audit below remains historical evidence for `5dade23`.

**Verdict: FAIL — IMPORTANT VISUAL OR FUNCTIONAL PROBLEMS REMAIN**

Audited on 2026-11-13 on the owner's Windows PC. This is an audit, not an implementation approval. Production files, credentials, authentication and unrelated work were not changed. No commit, push, merge or reset was performed.

## Scope and provenance

The reconstruction is in **`D:\VOICE AI-CINEMATIC`**, branch **`feature/cinematic-ui-reconstruction`**, commit **`5dade23da6f4f00d5a6a4a40d86daa88980ca285`**. Its parent is `850f355fe3657b341e629474f9cb408fd037047e`. This worktree was clean at audit start; `git diff --stat` was empty. The cinematic commit changes 11 paths, with 2,375 insertions and 47 deletions, plus two binary screenshots.

The IDE's original `D:\VOICE AI` worktree is a different baseline branch (`audit/p00-windows-baseline`, `0d2bd68030f339fdc197e69c57847fdc8ff8c992`) with existing dirty test files and untracked requirements/roadmap documents. Those were left alone. Other phase worktrees were not modified.

Changed paths reviewed:

| Path | Reconstruction change |
|---|---|
| `asher/ui/hud_telemetry.py` | New resource polling and actionable HUD WebChannel object |
| `asher/ui/views/companion_view.py` | HUD handlers; hide native controls when WebGL is active |
| `asher/ui/views/workspace.py` | COMMAND CENTER button |
| `asher/ui/web_orb/bridge.js` | HUD telemetry, task, speech and button wiring |
| `asher/ui/web_orb/index.html` | Full-screen HUD markup and styling |
| `asher/ui/web_orb/ultron_exact/orbScene.js` | Rings, ribbons, vortex particles, pedestal; preserveDrawingBuffer |
| `asher/ui/web_orb_widget.py` | HUD bridge registration and poller lifecycle |
| `docs/ui/ASHER_VISUAL_RECONSTRUCTION.md` | Implementation completion claims and instructions |
| `docs/ui/screenshots/asher_command_center_cinematic.png` | Implementer screenshot |
| `docs/ui/screenshots/orb_canvas.png` | Implementer screenshot |
| `scripts/capture_cinematic_hud.py` | Controlled speaking-state screenshot script |

No tests or dependency versions changed in that commit. Additional inspected sources include `ASHER_PRD.md`, `README.md`, `main.py`, `run_tests.ps1`, the release resource list, `asher/ui/window.py`, `views/presentation.py`, `views/companion_presentation.py`, `companion_state.py`, `web_orb/orb.js`, the Three.js postprocessing code, the home companion host/scene/procedural character, controller/voice presentation paths, and UI/orb/companion/adapter tests. The PRD's REQ-UI-01 through REQ-UI-05 and P11 acceptance requirements are the principal UI contract.

## Evidence boundaries

The **owner-supplied blue-and-gold image in this conversation** is the approved reference. It was viewed directly, not replaced with another image. No local original/hash was available for a reproducible pixel metric; comparisons below are qualitative, account for different viewport sizes, and do not claim pixel-perfect matching.

Three evidence types are kept separate:

1. **Real application:** `main.py --ui` with a disposable runtime directory, dry-run enabled, voice preload disabled, offline reasoning and no cloud credential supplied. Normal workspace, session failure message, F11 and emergency stop were observed. No personal files were acted on.
2. **Live production components:** unmodified `CompanionOrbHost` / `HomeCompanionHost` instantiated in explicitly labeled audit windows. These prove rendering and component behavior, not a real microphone, coding-agent session or task. The orb remained `standby`, audio level zero. No listening/thinking/speaking/working screenshot was manufactured.
3. **Controlled fixtures:** main-window contract checks, failed metric APIs, delayed GPU query, synthetic logging input, and a deliberate WebGL context loss. These are labeled as fixtures, not live workflow success.

The implementer's `capture_cinematic_hud.py:23–44` uses `DesktopController`, replaces `controller.status` with a hardcoded SPEAKING/microphone-active snapshot, and supplies the reference dialogue. Its screenshots are staged presentation evidence; they do not establish real speech, microphone, task, model or agent activity.

## Findings that block acceptance

| ID | Severity | Finding and proof |
|---|---|---|
| UI-01 | HIGH | **Production HUD invents operational facts.** In `index.html:1190–1220,1308,1332–1461,1524`, models are Online, voice/supervisor active, a fixed task is 72% complete, Codex Running, Antigravity Queued, recent activity checked, and Listening/Speaking labels coexist. The idle component's diagnostic state was standby with zero audio while all these claims were visible. Local Ollama `/api/tags` was unreachable in a separate read-only check. `push_active_task`, `push_orchestration`, `push_recent_activity` have no production callers; `connectHud` does not subscribe to the latter two signals. REQ-UI-01/03 fail. |
| UI-02 | HIGH | **Manual immersive entry does not persist with mic off.** The new workspace button calls `_set_companion_mode(True)`, but `CompanionPresentationMixin._sync_mode_for_status:71` immediately derives the mode solely from voice state. A controlled real-window fixture entered fullscreen, then returned to workspace on `_refresh_status`. Refresh runs every 500 ms. Actual F11 from workspace did not enter immersive mode; the method explicitly returns False there. Documentation promises F11 from anywhere and voice intents for which no implementation was found. |
| UI-03 | HIGH | **Controls misrepresent behavior.** `companion_view.py:116–119` maps Pause Task to `stop_current_task`, which cancels the request in `window.py:246`. The fixture observed cancellation dispatch. Settings and navigation actions emitted by `bridge.js:177` have no registered handlers; several other visible buttons have no listener. Navigation only changes its selected CSS class. |
| UI-04 | HIGH | **Major reference fidelity gaps remain.** Live screenshots show a tall wire-lattice orb with thin orange paths, intermittent white/cyan overexposure and sprawling rings, rather than the reference's contained spherical mass of intertwined gold/blue energy. The emitter platform is largely below/behind the speech banner; curved environmental lighting and framed gold glass panels are much flatter. See comparison below. |
| UI-05 | HIGH | **Telemetry can block Qt and fabricates failure values.** `HudTelemetryPoller._poll` runs on the GUI thread, synchronously calls `nvidia-smi` with a 0.6 s timeout (`hud_telemetry.py:120–139,211–234`). A simulated 250 ms query produced a 255.13 ms heartbeat gap. Failed RAM/CPU/GPU APIs returned 45/12/0, presented as measurements. The histogram is a fixed array, not measured resource history. |
| UI-06 | HIGH | **State language is incomplete and visible state is misleading.** Authoritative controller events do reach Python and JS, but `orb.js:40` collapses executing/observing into thinking and error/paused/locked into idle. `setAudioLevel:102` only stores the value. Speaking zoom is a state-gated sinusoid, not measured audio. New HTML hides real state/message nodes and continuously displays Listening/Speaking decorations. This is a mixed inherited/new gap, not a claim that all state plumbing was introduced by this commit. |
| UI-07 | MEDIUM | **Hidden/fallback telemetry keeps running.** The live component became invisible and inactive when switched to another tab, but `poller_active` stayed true. The same occurred when minimized and after a renderer error. `_sync_rendering`/`_activate_fallback` never stop the new poller; only shutdown does. Rendering itself did suspend correctly. |
| UI-08 | MEDIUM | **New HUD input logging lacks redaction/bounds.** `AsherHudBridge.hudAction:168–177` logs raw action/payload before lookup. A synthetic credential-like payload was retained in captured logging. This is a demonstrated logging defect, not evidence that a real credential leaked or a policy bypass succeeded. |
| UI-09 | MEDIUM | **Accessibility/responsive gaps.** New nav items are clickable divs without keyboard roles/tabindex. CSS wave/ECG animations loop independently of the renderer's reduced-motion setting; no corresponding HUD reduced-motion handling exists. At a 1274×730 CSS viewport/125% scale, bottom controls were clipped; larger settled 1280×760 and 1536×794 component viewports fitted the buttons. Text is small and low-contrast in several HUD areas. |
| UI-10 | MEDIUM | **Context-loss state is not reported.** Real `WEBGL_lose_context` injection made the context lost while Python still reported `uses_webgl=True` and no error. Explicit restoration recovered it. A separately injected bridge renderer error correctly selected native fallback. Context-loss detection differs from the already-working reported-error path. |
| UI-11 | MEDIUM | **Postprocessing disposal is incomplete by source inspection.** `orbScene.js:1172` calls composer/renderer disposal but not bloom/chromatic pass disposal. Bundled `EffectComposer.dispose:354` only disposes its two targets and copy pass; `UnrealBloomPass.dispose:210` owns additional targets/materials. A long-term GPU leak was not measured. This cleanup gap is inherited, retained by the reconstruction. |
| UI-12 | MEDIUM | **Completion evidence overstates coverage.** `ASHER_VISUAL_RECONSTRUCTION.md:3,100,115–139` claims verified completion, nonblocking GPU queries, F11/voice entry and fluid viewport math. Source/runtime contradict these. No test changed, and existing WebGL tests explicitly avoid a real Chromium/WebGL context. Old geometry-constant assertions are not visual acceptance. |

Performance is an additional acceptance concern: a short shared-machine sample showed ~20 Hz browser animation callbacks and ~67 ms p95 intervals. It does not support a smooth/guaranteed-60-FPS claim. See the measured scope below rather than attributing all machine GPU use to ASHER.

## Visual reference comparison

Reference: the supplied 1672×941 image. Independent live evidence: [idle component](audit-evidence/idle-orb-1280x760.jpg), [larger settled viewport](audit-evidence/idle-orb-maximized-125pct.jpg), [smaller high-DPI viewport](audit-evidence/idle-orb-125pct.jpg). These are component windows, not authenticated live-voice fullscreen sessions.

| Aspect | Expected / observed | Likely cause and correction scope | Importance |
|---|---|---|---|
| Composition, orb scale | Reference orb is contained between panels and above its platform. Delivered orb/trails occupy most center height and run behind lower overlays. | Camera/projection uses the whole browser viewport while `.center-viewport` is only an overlay; align scene framing with the actual center region. `index.html:41–55,126`, `orbScene.js:29`, `orb.js:26`. | HIGH |
| Silhouette and energy | Reference has dense, volumetric intertwined blue/gold structures; delivered shape reads as tall wire lattice with thin sweeping tubes. | Existing latitude/longitude shell remains visually dominant; new six tubes and 3,200 vortex points do not produce equivalent density/shape. Tune existing layers, not replace the architecture. `orbScene.js:177,194,808–881`. | HIGH |
| Color/exposure | Reference combines rich gold and electric blue with controlled hotspots. Delivered blue/white dominates and periodically blows out the center; gold is mostly fine lines. | Existing blue grading, additive material layers and bloom interact with new colors. Adjust color/exposure/layer balance after profiling. `orbScene.js:43–87,99,820–830,1147`. | HIGH |
| Holographic platform | Reference has a visible bright concentric emitter below the orb. Delivered pedestal is faint/occluded and trails extend beneath the banner. | Pedestal y=-2.18 is attached to the orb group and current camera framing; keep it visible in the established center composition. `orbScene.js:884` onward. | HIGH |
| Panels and glass | Broad left/right region arrangement exists. Delivered cards are flatter, simpler cyan outlines; reference has strong chamfered gold/cyan framing, layered surfaces and depth. | CSS cards/header shapes and weak environmental layering. Correct within chosen design. `index.html` HUD/card styles. | MEDIUM |
| Lighting/environment | Black/midnight canvas, cyan and warm accents exist. Curved ceiling/floor lighting in the reference is reduced to mostly flat strips and rings. | CSS environment and scene light-layer composition. No evidence of equivalent spatial lighting. | MEDIUM |
| Typography/spacing | Reference has readable headings and a roomy multiline speech area. Delivered HUD uses dense 10–12 px text and a small single-line-like speech banner. | Fixed column/row dimensions and font choices; responsive layout is absent. | MEDIUM |
| Animation | Actual 3D moves, including visible changing orbit orientation and core brightness. Smoothness and state accuracy do not match completion claims. | See frame proxy, state collapse, audio scalar not consumed and independent CSS loops. | HIGH |

This is a recognizable implementation of the broad layout and palette, not evidence that the approved cinematic design was faithfully completed.

## Orb, architecture and security assessment

**Genuine live Three.js/WebGL: PASS.** A PerspectiveCamera, real geometry, shader materials, particles, CatmullRom tube energy ribbons, orbital groups, emitter lines, RenderPass, UnrealBloomPass and a chromatic shader are present. An independently constructed production orb loaded on the actual GPU, reported a healthy WebGL2 context and visibly changed across captures. It is not a screenshot, video or CSS-only effect. It builds on the existing substantial ULTRON renderer with significant additions; that is distinct from meeting the approved orb appearance.

CPU particle updates, hundreds of existing mesh/line objects, bloom passes and the newly enabled `preserveDrawingBuffer:true` are candidates for profiling, not established individual causes of the measured frame times. DPR is capped at 2; no adaptive quality/FPS strategy was demonstrated. Renderer RAFs and resize observers have owned shutdown paths, and hidden/minimized animation suspension worked. Postprocessing cleanup and context failure reporting still need attention. No shader compilation failure occurred during ordinary rendering; forced shader failure and long soak were not run.

The existing Qt/state architecture is retained. State events cross a Qt signal into `_on_state_event`, with request freshness checks; audio presentation reads real microphone scalars, and the home companion has a separate playback envelope. The new HUD is only partially connected to those sources. No duplicate UI framework or new dependency was introduced. The telemetry poller's description as a background poller is inaccurate.

The local WebEngine profile blocks remote URL access from local content. Text updates use `textContent`, including overlay text; no new HTML-injection sink was found in the reviewed update paths. The new HUD exposes a general action slot, but registered callbacks still call existing controller/window operations; no arbitrary shell/file API or authentication shortcut was found. This is source-level assurance, not a penetration-test verdict. Raw logging needs correction. Native confirmation UI remains outside the WebGL canvas; hiding the truthful native privacy badge while displaying fixed cloud Online text is a privacy/usability regression even though it does not itself enable cloud transmission.

## HUD data inventory

| Panel/data | Status | Actual producer / limitation |
|---|---|---|
| Clock/date | PASS | Local JS Date, updated every second |
| Qwen/Ollama | FAIL | Static Online; no discovery binding; localhost API unreachable during audit |
| Cloud/provider/model | FAIL | Static GPT-6.1 Sol Online; disposable real app correctly said local reasoning only |
| CPU/RAM | PARTIAL | Win32 measurements when successful; invented first/error values |
| GPU | PARTIAL | NVIDIA global utilization query, unavailable incorrectly rendered as 0; not ASHER-specific |
| Resource histogram | FAIL | Fixed decorative array, not measured history |
| Voice state / waveform | FAIL | Static Listening/Speaking/Active and timed CSS waves; authoritative scalar reaches JS but is not rendered by the orb |
| Active project / supervisor | FAIL | Fixed UI Revamp title / Active, no project/job subscription |
| Codex / Antigravity | FAIL | Fixed Running/Queued; producer methods unused and JS subscriptions missing |
| Task steps / progress / verification | FAIL | Static checks, timer and 72%; updater does not render incoming steps |
| Recent activity / execution logs | FAIL | Static examples with no demo label, no real feed |
| Memory | INCOMPLETE | Navigation icon exists; no working HUD memory panel or data subscription |
| Speech text | PARTIAL | Real nonempty overlay can replace text; empty updates leave staged/stale content |

## Male/female companion modes

The default `ASHER_CHARACTER_RENDERER=anime` path displays **image-based Qt fallbacks**, independently captured for [male](audit-evidence/male-component.jpg) and [female](audit-evidence/female-component.jpg). Moving/breathing a flat image is not a 3D character.

An explicit **component-test-only** opt-in, `ASHER_CHARACTER_RENDERER=vrm`, successfully loaded **genuine articulated procedural 3D male/female characters**: [independent screenshot](audit-evidence/opt-in-procedural-companions.jpg), [diagnostics](audit-evidence/companion-3d-diagnostics.json). `home_companion/companion_scene.js:182` constructs these locally; `procedural_character.js` supplies articulated meshes. The optional `male_asher.vrm` and `female_asher.vrm` assets are absent. Thus it would also be false to say no real 3D implementation exists. Default production mode is not 3D; imported avatar quality/asset acceptance, speech animation with actual TTS and sustained GPU behavior remain unverified. These paths are inherited, not newly implemented in the cinematic commit. Speaker authentication is deferred and is not a defect.

## Runtime and performance

Windows 11 Home Single Language 10.0.26300, i7-13650HX (20 logical processors), 25,480,257,536 bytes physical RAM, RTX 4060 Laptop GPU (8,188 MiB reported), NVIDIA driver 610.62, Python 3.12.3, PySide6 6.11.2. Browser DPR observed 1.25. VS Code and Antigravity were also open; this was not an isolated benchmark.

| Measurement | Observed result and limit |
|---|---|
| Renderer readiness | First successful ready observation at 2.69 s in a 2 s poll; warm component startup, not precise cold application startup |
| Browser RAF cadence | 952 intervals at elapsed 44.719 s: p50 49.9 ms (~20.04 Hz), p95 66.6 ms. Proxy for animation scheduling, not GPU timer-query FPS |
| Visible process family | Median 7.565% total CPU (151.3% of one logical CPU), summed working set 1,674.2 MiB, private 1,632.8 MiB; samples 2–20 |
| Minimized process family | Median CPU rounded to 0%, working set 1,490.4 MiB, private 1,453.9 MiB; samples 35–54. Animation inactive, telemetry timer still active |
| GPU utilization | Machine-wide range 13–66%; cannot attribute to ASHER. No per-ASher VRAM measurement claimed |
| Memory trend | Visible private memory warmed from 1,581.5 to 1,683.1 MiB in the selected window, then lower/flat while minimized. Insufficient duration to infer a leak |
| Fullscreen latency | Offscreen main-window fixture entered in 13.41 ms, then refresh reset it. This is not a real display-transition latency measurement |
| Voice/AI contention, cold startup, 8-hour memory/CPU | NOT RUN |

Raw samples and probe helpers are in local ignored `logs/ui-audit/`; portable summaries are under `docs/ui/audit-evidence/`. [Performance summary](audit-evidence/performance-summary.json), [controlled defect probes](audit-evidence/negative-results.json), [context loss](audit-evidence/context-results.jsonl). Do not infer acceptable long-term performance from this short run. Profile draw calls, remove screenshot-only buffer preservation unless required, move GPU polling off Qt, and evaluate adaptive DPR/bloom/FPS/native fallback with explicit budgets in a separate implementation task.

## Regression and acceptance status

`run_tests.ps1` exited **0**: **698 tests, 193.205 s, OK**, syntax/import checks and offline voice normalization smoke passed. An independent focused rerun exited **0**: **79 tests, 15.048 s, OK**. The subset is included in the full suite, not 79 additional distinct tests.

The real workspace rendered, displayed local-only privacy/session failure truthfully, accepted navigation and emergency stop, and showed Stopped/microphone stopped afterward. No active external task existed, so this does not prove stopping an in-flight side effect. Default/manual cinematic entry fails its intended persistence contract. The audit's disposable owner session required reauthentication and later expired; no authentication was automated or bypassed.

Text/provider/tool/controller/security/cancellation/memory/supervisor behavior has regression-fixture coverage in the passing full suite. **Real** text reply, wake word, ASR, TTS, barge-in, cloud execution, local Qwen inference, Windows/file/browser actions, running-task cancellation, project supervision and permission approval were **NOT RUN end to end in this audit**. Microphone owner participation was requested but not received during this run. Model inference could not be validated from the unreachable local API. These limits do not establish new regressions, but they prevent claiming full preservation through live acceptance.

Immersive ESC/task-preserving return, real-voice fullscreen transitions, rapid mode switching, 100–200% scaling, three target resolutions, multiple monitors, real microphone failure and GPU/AI contention require the owner acceptance procedure in the test report after corrections. Fullscreen entry/exit and native fallback have existing deterministic fixture coverage; these are not live owner workflow proof.

## Answers for owner acceptance

1. **Approved design genuinely completed?** Partially implemented layout/palette; important fidelity gaps prevent acceptance.
2. **Live sophisticated blue/gold 3D orb?** Yes, genuine layered Three.js; delivered visual shape/color and performance still need work.
3. **Immersive fullscreen works?** It can enter in fixtures, but manual default entry resets and F11 cannot enter from workspace. Not accepted.
4. **Real state driven?** Core event path exists; visible HUD/state distinctions and audio reaction are incomplete/misleading.
5. **Truthful HUD?** No. This is the principal release blocker.
6. **Male/female genuinely 3D?** Default images; explicit opt-in procedural 3D works. Optional imported VRMs absent.
7. **Acceptable performance on this PC?** Not established; short measurements raise a clear concern.
8. **Existing features preserved?** Automated regression suite passes; broad real voice/tool/model acceptance remains unrun.
9. **What remains?** Address UI-01 through UI-12 and profile/render/accessibility gates in the fix list, with targeted new tests.
10. **Ready for final visual approval?** No. Re-audit factual status, controls, reference framing and measured behavior first.

Implementation corrections require a separate task. This audit makes no production changes.
