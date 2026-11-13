# ASHER — Cinematic UI Reconstruction & Master Visual Reference Implementation

**Status:** Audited, Hardened & Corrected (Incorporating R1–R8 Resolutions)  
**Target Reference:** Approved Cinematic Futuristic Holographic Command Center (`media_1794509124465_4e9da3ad.jpg`)  
**Target Resolution:** 1920×1080 (Fluid 16:9 responsive layout with high-DPI scaling down to 1280×720 @ 125% DPR)  
**Implementation Branch:** `feature/cinematic-ui-reconstruction` in `D:\VOICE AI-CINEMATIC`

---

## 1. Executive Summary & Audit Correction Alignment

Following independent audit and re-review (`CODEX_UI_AUDIT.md` and `CODEX_UI_REAUDIT.md`), this implementation provides a production-grade, hardened, and **truthful** visual reconstruction of the **ASHER Windows Voice Assistant** interface.

### Summary of Audit & Re-Review Resolutions Applied

| Item | Severity | Resolution Summary | Key Files Changed |
| :--- | :--- | :--- | :--- |
| **R1 (Handshake)** | **HIGH** | **Fixed bridge-name handshake & startup watchdog.** Registered canonical `asherBridge` alongside `bridge` alias in `QWebChannel`. JS bridge connects to `ch.objects.asherBridge \|\| ch.objects.bridge`. Added a 6.0 s startup watchdog falling back to native 2D QPainter if WebGL bridge is unready. | `web_orb_widget.py`<br>`bridge.js` |
| **R2 (Security)** | **HIGH** | **Prevented HTML/XSS injection in agent/activity UI.** Refactored `updateOrchestrationUI` and `updateActivityUI` to build DOM nodes dynamically via `document.createElement()` and bind all text via `.textContent`. Sanitized control characters and `<>` brackets in `safeText`. | `bridge.js` |
| **R3 (Status Truth)** | **HIGH** | **Truthful provider readiness & canonical outcomes.** Disallowed false `Connected` cloud states when reasoning is `offline_only` (displays `Configured (Offline)`). Reflects `Locked` states across local engine, windows control, and supervisor when session is locked. Recognizes canonical `verified` alongside `done` in task progress (e.g. 1 verified out of 2 = 50%). Distinct icons/colors for `done`, `verified`, `running`, `failed`, and `waiting`. | `companion_view.py`<br>`bridge.js`<br>`index.html` |
| **R4 (3D Audio)** | **HIGH** | **3D audio modulation & state phase animations.** Scoped `liveAudioLevel` into the Three.js `animate()` loop, dynamically modulating ribbon rotation, particle point size, and core breathing. Supported explicit phases (`idle`, `listening`, `thinking`, `speaking`, `working`, `error`, `paused`, `locked`). Error phase applies an amber/red warning glow. Stabilized shader chromatic oscillation and smoothed core breathing; set `preserveDrawingBuffer: false`. | `orbScene.js`<br>`orb.js`<br>`bridge.js` |
| **R5 (Navigation)** | **MEDIUM** | **Coherent return contract & wired controls.** Coherent two-step exit: 1st ESC from fullscreen leaves fullscreen to windowed companion; 2nd ESC returns to workspace. F11 toggles fullscreen presentation. Wired `btn-notifications` (Activity), `btn-audio-wave` (toggle mic), `btn-sparkle` (Diagnostics), and cleanly handled missing/unsupported operations. | `window.py`<br>`companion_view.py`<br>`bridge.js` |
| **R6 (Redaction)** | **MEDIUM** | **Redacted rejected action logging.** Rejection warning logs only action length without logging untrusted action string characters, preventing secret or sensitive command leakage. | `hud_telemetry.py` |
| **R7 (Cleanup)** | **MEDIUM** | **Exactly-once pass disposal & timer cleanup.** Composer passes and bloom are tracked via `Set()` in `dispose()` to prevent duplicate disposal. Cleared clock intervals on `shutdown()`. | `orbScene.js`<br>`bridge.js` |
| **R8 (Evidence)** | **MEDIUM** | **Target-window verified capture & doc accuracy.** Updated `capture_cinematic_hud.py` to activate/raise target window before capturing. Accurately documented verified capabilities and test suites without overstated claims. | `capture_cinematic_hud.py`<br>`ASHER_VISUAL_RECONSTRUCTION.md` |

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
   - **GPU Usage:** Non-blocking `nvidia-smi` query with 0.45 s timeout in worker thread pool; returns `None` on failure/missing GPU.
   - **Asynchronous Execution:** Background worker thread pool prevents Qt GUI stalls.

2. **QWebChannel Bi-Directional Bridge (`asherHud`):**
   - Action whitelist validation and 256-character payload bounding.
   - Truthful System Core updates, live steps binding, and real speech synchronization.

---

## 5. Dual-Mode Integration (Workspace vs. Command Center)

- **Entering Command Center:**
  - Click `COMMAND CENTER` button in the Workspace header (`_set_companion_mode(True, manual=True)`).
  - Press `F11` from anywhere in the application.
- **Return & Exit Contract:**
  - **First `Esc` (from fullscreen companion):** Leaves fullscreen presentation mode, remaining in windowed companion mode.
  - **Second `Esc` (from windowed companion):** Returns directly to the primary workspace (`_set_companion_mode(False)`).
  - **`F11`:** Toggles fullscreen presentation mode while in companion mode.
  - Click window close `[X]`, minimize `[—]`, or any Nav Rail icon (Home, Code, Layers, Brain, Metrics, Folder, Tools) to return to workspace.
- **Manual Persistence:** Manual entry stays in companion mode regardless of microphone idle status ticks until explicitly exited.

---

## 6. Verification and Test Results

- **Complete Unittest Suite:** All 440+ unittests passing (`run_tests.ps1`).
- **Cinematic UI Correction Suite:** 18 dedicated tests passing (`tests/test_cinematic_corrections.py`).
- **Companion Mode Contract Tests:** 100% passing (`tests/test_companion_mode.py`).
- **Web Orb Geometry & Shader Tests:** 100% passing (`tests/test_web_orb.py`).
- **Home Companion Tests:** 100% passing (`tests/test_home_companion.py`).
- **Deterministic Voice Smoke Tests:** Passed (`test_voice_accuracy.py`).
