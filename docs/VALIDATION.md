# Web interface verification

- 333 Python tests passed, including six new web bridge boundary tests.
- Existing native-view regression tests used ASHER_WEB_UI=0 to exercise the fallback;
  the new bridge tests ran alongside them.
- 15 additional checks passed in the real QtWebEngine view with a test controller:
  controller submission, non-executing suggestions, HTML escaping, voice state,
  emergency stop/reset, input disabling, navigation, companion return and compact sizing.
- Actual application screenshot inspected at 1440×960; the compact 1120×720 layout was exercised for overflow and composer visibility.
- Tests use an in-memory controller for voice and actions; they do not establish Windows
  microphone latency, real app execution or model quality. No live audio demonstration is claimed.
- Native management pages are retained. The anime images are still not rigged 3D models.

Run the existing suite against the fallback on Windows:

```powershell
$env:ASHER_WEB_UI="0"
.\.venv\Scripts\python.exe -m unittest discover -s tests
Remove-Item Env:ASHER_WEB_UI
```

# Clean conversation UI verification

327 tests passed, including message escaping, conversation preservation across view switches,
non-executing suggestions, existing voice/runtime, permissions and renderer lifecycle coverage.
Inspected real Qt application screenshots at 1440×900 and compact window size.
Verified that the revealed Three.js page viewport matches the native host (556×482),
correcting its initial hidden 100×30 viewport.
The screenshots use a test controller, not a live microphone or conversation model.
Linux software rendering emitted Qt/Chromium graphics warnings. Windows hardware validation
is still required; this is not a production-readiness certification.

# Studio UI verification

325 tests passed after the UI revision. Real QtWebEngine Home orb verified.
Rendered and inspected at 1440×900 and 1024×720; command entry remains visible.
Screenshots show an idle test controller, not live microphone or model execution.

# Verification for this update

- Full Python unittest suite: **325 tests passed** in 6.408 seconds.
- Python compilation succeeded for the application and setup script.
- Linux offscreen Qt: original male/female artwork rendered and visually inspected.
- Real QtWebEngine: WebGL orb rendered; verified Home -> active voice orb -> standby Home.
- Screenshots under `docs/assets/revision-*.png` use **simulated UI states**, not a live voice demonstration.
- Added coverage for shared-mode opt-in/revocation, ordinary guest denial, VoiceGuard bypass only
  in shared mode, tool execution in dry run, emergency stop, speech-model reuse, microphone-free
  warmup, session-bound confirmations, failed/successful device verification, and model settings
  saved only after a valid planner reply.

Run locally from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe check_asher.py --ollama
```

What these tests do not establish:
- Windows microphone, SAPI playback, device credential UI, CUDA latency, or actual app control.
- Any measured reduction in end-to-end Windows response time.
- WakeNet V2 accuracy, real-world false-wake rates, or secure speaker/replay authentication.
- Availability/quality of a model installed on the user's laptop. SETUP_BRAIN performs that local check.
- A rigged anime character pair: only the original image artwork is restored by default.

The offscreen rendering run emitted Qt paint/profile and hidden-framebuffer warnings; the
visible anime and WebGL screenshots were inspected successfully. This is a development update,
not a production-readiness certificate. Keep the updater's backup until laptop verification passes.
