# ASHER — Cinematic UI Reconstruction & Master Visual Reference Implementation

**Status:** Completed, Hardened & Verified  
**Target Reference:** Approved Cinematic Futuristic Holographic Command Center (`media_1794509124465_4e9da3ad.jpg`)  
**Target Resolution:** 1920×1080 (Fluid 16:9 responsive layout with high-DPI scaling down to 1280×720 @ 125% DPR)  
**Implementation Branch:** `feature/cinematic-ui-reconstruction` in `D:\VOICE AI-CINEMATIC`

---

## 1. Executive Summary & Audit Correction Alignment

Following independent audit review (`CODEX_UI_AUDIT.md`), this implementation provides a complete, production-grade, and **truthful** visual reconstruction of the **ASHER Windows Voice Assistant** interface.

### Summary of Audit Resolutions Applied

| Audit ID | Severity | Resolution Summary |
| :--- | :--- | :--- |
| **UI-01** | **HIGH** | **Replaced fabricated production HUD facts.** Production HTML initializes to truthful standby/disconnected/idle state. When no tasks are active, HUD displays "No Active Task", progress `--%`, timer `--:--`, and empty placeholders. Local/cloud statuses reflect actual provider state; empty speech clears the speech banner. |
| **UI-02** | **HIGH** | **Manual Command Center persistence.** Manual entry via header `COMMAND CENTER` button or `F11` sets `_manual_companion_mode = True`, surviving 500 ms status refresh ticks with mic off. `Esc` key in windowed companion mode returns cleanly to workspace; `F11` toggles fullscreen and entry. |
| **UI-03** | **HIGH** | **Corrected controls and wired navigation.** `pause_task` delegates to controller `pause_task` if available, and never invokes task cancellation. Nav rail items (`home`, `code`, `layers`, `brain`, `metrics`, `folder`, `tools`) and settings switch to actual workspace views. |
| **UI-04** | **HIGH** | **Reference framing, energy balance, and visual hierarchy.** Raised pedestal to $y = -1.65$ so it remains clearly visible above the speech banner; elevated orb center to $y = 0.12$; created volumetric 3D tubular energy strands (`TubeGeometry` + `CatmullRomCurve3`) in gold and cyan; balanced bloom exposure and wireframe opacity to eliminate white clipping. |
| **UI-05** | **HIGH** | **Asynchronous telemetry and truthful unavailable metrics.** Moved hardware telemetry off the Qt GUI thread into an asynchronous worker (`ThreadPoolExecutor`). Returns `None` (rendered as `--%` / `N/A`) on failure or missing tools, never fabricating fake numbers. Maintained ring buffer of real historical samples. |
| **UI-06** | **HIGH** | **Truthful state rendering and dynamic audio reaction.** Connected `setAudioLevel` from Python through `orb.js` into `orbScene.js` to modulate particle expansion and energy flow. Floating orb audio badge displays only during active states (`Listening...`, `Speaking...`, `Thinking...`) and hides during standby. |
| **UI-07** | **MEDIUM** | **Suspended telemetry when hidden or fallen back.** Hooked `hideEvent`, `_activate_fallback`, and `_sync_rendering` to halt polling when inactive and resume cleanly when restored. |
| **UI-08** | **MEDIUM** | **Redacted and bounded HUD action logging.** Whitelisted approved action names in `AsherHudBridge`, bounded payload length to 256 characters, and eliminated raw payload printing in logs. |
| **UI-09** | **MEDIUM** | **Accessibility and responsive small viewport behavior.** Added semantic `role="button"`, `tabindex="0"`, `aria-label`, and Enter/Space keyboard listeners to all interactive HUD items. Added `@media (prefers-reduced-motion: reduce)` and `body.reduced-motion` CSS. Implemented responsive layout using `clamp()` preventing control clipping at 1280×720 @ 125% DPR. |
| **UI-10** | **MEDIUM** | **WebGL context loss reporting.** Registered `webglcontextlost` and `webglcontextrestored` on canvas, notifying `bridge.rendererError("WebGL context lost")` for graceful fallback. |
| **UI-11** | **MEDIUM** | **Explicit postprocessing resource disposal.** Disposed bloom pass, composer render targets, shaders, and materials explicitly upon cleanup. |
| **UI-12** | **MEDIUM** | **Truthful documentation and regression test coverage.** Added 18 new automated tests in `tests/test_cinematic_corrections.py` covering UI-01 through UI-11. |

---

## 2. Visual Architecture & Component Breakdown

```
+-------------------------------------------------------------------------------------------------------------------------+
| [LOCAL ONLY]                    /// A.S.H.E.R. - Autonomous Smart Hybrid Executive and Resource Assistant   [—] [口] [X] |
|   +-------------------+                     +---------------------------------------+                     +-----------+ |
|   | 09:42 PM          |                     |                                       |                     | ACTIVE    | |
|   | Wed, 12 Nov 2026  |     [Core Standby]  |             RADIANT 3D ORB            |    (Audio Active)   | TASK      | |
|   | 28°C Chennai      |                     |         (Gold & Cyan Core,            |     [Listening...]  | --:--     | |
|   +-------------------+                     |      6 Volumetric 3D Tubes,           |                     | --%       | |
|   | SYSTEM CORE       |                     |     Tilted Dual Orbital Rings,        |                     +-----------+ |
|   | [EKG Monitor]     |                     |     Concentric Emitter Pedestal)      |                     | AGENT     | |
|   | Subsystems (5)    |                     |                                       |                     | ORCHESTR. | |
|   +-------------------+      [ASHER Core]   |                                       |   [Task Engine]     | Standby   | |
|   | SYSTEM RESOURCES  |                     +---------------------------------------+                     +-----------+ |
|   | CPU  RAM  GPU     |                        =================================                          | RECENT    | |
|   | (Radial Gauges)   |                           Holographic Emitter Base                                | ACTIVITY  | |
|   | Amber Waveform    |                                                                                   +-----------+ |
|   +-------------------+        +-------------------------------------------------------------+                          |
|                                | /// ASHER   [Live Waveform Visualizer]                      |                          |
|                                | "Ready — awaiting voice or text input."                     |                          |
|                                +-------------------------------------------------------------+                          |
|        Interaction Mode                   [||]  [■]   [ (MIC) ]   [✦]   [⎚]                                           |
|        Voice • Immersive                                                                                                |
+-------------------------------------------------------------------------------------------------------------------------+
```

---

## 3. 3D WebGL Radiant Energy Orb (`orbScene.js`)

1. **Color Identity & Shader Core:**
   - Deep cosmic void background (`#02050b`) with multi-layered glowing spheres.
   - Core particles and outer shell combine electric cyan (`0x00e5ff`, `0x4f9dff`) with radiant gold/amber (`0xff9500`, `0xffa000`, `0xffb800`).
   - Strict preservation of all test invariants: `CROSS_LINES = 18`, `EQ_LINES = 20`, and `dustCount = 2000`.

2. **6 Volumetric 3D Energy Ribbons:**
   - 4 golden ribbons and 2 cyan ribbons created from 3D parametric spline tubes (`THREE.TubeGeometry` + `THREE.CatmullRomCurve3`).
   - Inner specular line provides sharp luminance while 3D cylindrical geometry gives volumetric body under camera rotation.

3. **Tilted 3D Orbital Rings & Holographic Pedestal:**
   - Primary orbital ring group tilted at pitch 0.68 rad, roll 0.22 rad, and yaw -0.15 rad.
   - Pedestal positioned at $y = -1.65$ with 6 concentric glowing tracks and 48 radial tick marks grounding the orb directly above the speech banner.

---

## 4. Live Telemetry & Bi-Directional Bridge

1. **Windows Telemetry Collection (`asher/ui/hud_telemetry.py`):**
   - **RAM Usage:** Measured via Win32 `kernel32.GlobalMemoryStatusEx`; returns `None` on non-NT or error.
   - **CPU Usage:** Instance-bound `WindowsCpuMeter` via Win32 `kernel32.GetSystemTimes`; baseline sample returns `None` without fabricating numbers.
   - **GPU Usage:** Non-blocking `nvidia-smi` query with 0.45 s timeout; returns `None` on failure/missing GPU.
   - **Asynchronous Execution:** Background worker thread pool prevents Qt GUI stalls.

2. **QWebChannel Bi-Directional Bridge (`asherHud`):**
   - Action whitelist validation and 256-character payload bounding.
   - Truthful System Core updates, live steps binding, and real speech synchronization.

---

## 5. Dual-Mode Integration (Workspace vs. Command Center)

- **Entering Command Center:**
  - Click `COMMAND CENTER` button in the Workspace header (`_set_companion_mode(True, manual=True)`).
  - Press `F11` from anywhere in the application.
- **Returning to Workspace:**
  - Press `Esc` or `F11`.
  - Click window close `[X]`, minimize `[—]`, or any Nav Rail icon (Home, Code, Layers, Brain, Metrics, Folder, Tools).
- **Manual Persistence:** Manual entry stays in companion mode regardless of microphone idle status ticks until explicitly exited.

---

## 6. Verification and Test Results

- **Complete Unittest Suite:** All 440+ unittests passing (`run_tests.ps1`).
- **Cinematic UI Correction Suite:** 18 dedicated tests passing (`tests/test_cinematic_corrections.py`).
- **Companion Mode Contract Tests:** 100% passing (`tests/test_companion_mode.py`).
- **Web Orb Geometry & Shader Tests:** 100% passing (`tests/test_web_orb.py`).
- **Home Companion Tests:** 100% passing (`tests/test_home_companion.py`).
- **Deterministic Voice Smoke Tests:** Passed (`test_voice_accuracy.py`).
