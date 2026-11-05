# P03 verified Windows and file operations

- Added process-matched window focus/enumeration and independent graceful-close verification.
  UWP Calculator waits for its hosted process; unsuccessful focus remains unverified.
- Added output-volume/mute inspection using the existing Core Audio read-back interface.
- File paths reject root escapes, links/reparse points, alternate streams and Windows device names.
  New folder/copy/move tools retain device authentication and refuse destination overwrite.
- Text writes now create new files exclusively; existing files are refused. This intentionally removes
  implicit replacement and fixed staging-file writes. Cross-volume moves are also refused.
- Key/click dispatch stays unverified; OCR now requires strong authentication and allowed-root paths.
- Added the missing pinned WinRT Foundation 3.2.1 projection, required by Windows Hello's async API.
- Proof, compatibility limits and owner checks: [P03 handoff](roadmap/handoffs/P03.md).

# P02 voice reliability slice

- Provisional decoder previews are presentation only; utterance finalization is required before
  intent/tool execution. Cancelled captures and capped utterances are discarded.
- PTT stops prior speech and preserves the echo tail guard. Pending native TTS stops keep microphone
  ingestion suppressed; slow stop calls no longer block the caller indefinitely.
- Microphone callback capture has bounded buffering, stall detection and at most two reopen attempts.
  Unsupported formats pause voice with text fallback available; devices are not silently switched.
- Added bounded, request-correlated stage timings and read-only device/readiness diagnostics.
  Diagnostic logs omit transcript/reply text and raw audio.
- Windows speech quality gate remains open: [owner trial procedure](VOICE_VALIDATION_P02.md)
  and [P02 handoff](roadmap/handoffs/P02.md). No WER, false-wake rate or audible interruption latency is claimed.

# P01 canonical action outcomes

- Tool dispatch acceptance is separate from verified user outcomes. Consumers should use
  `ToolResult.outcome` / `ExecutionUpdate.outcome`; the legacy `success` boolean and
  `complete` event remain compatible and do not prove a live postcondition.
- Added graded verification with sourced evidence, step postconditions, request/step/attempt
  identity, and independent observers for app opening, audio controls and text-file writes.
- Unverified dependencies and unknown non-idempotent timeouts pause execution. Automatic
  retries require registry-declared idempotency and re-enter the existing policy boundary.
- Existing desktop cards show canonical outcomes; dry runs remain explicitly simulated.
- Scope, checks and remaining verifier/shutdown limitations: [P01 handoff](roadmap/handoffs/P01.md).

# Local web interface revision

- Rebuilt the main workspace in HTML/CSS/JavaScript, rendered inside QtWebEngine.
- Bundled Geist font, vector icons, calm neutral surfaces, responsive sidebar and multiline composer.
- Enter sends, Shift+Enter inserts a line break, Ctrl+L focuses input.
- Live conversation, microphone toggle, emergency stop/reset, session verification and pending approvals
  use the existing desktop controller. No replacement action engine or shell endpoint.
- Suggestions only prefill. HTML in messages is rendered as text, never executed.
- Sealed local assets, blocked remote navigation, no external scripts/fonts, no localhost HTTP server.
- Duplicate web submissions are blocked while a request is in progress.
- Original companion presentation and native management pages remain available.
- Native fallback retained when WebEngine is missing or fails; ASHER_WEB_UI=0 selects it explicitly.

# Clean conversation UI revision

- White canvas, quiet navigation, restrained typography and one main message box.
- Home conversation feed uses the existing controller and escapes message HTML.
- Composer stays visible; voice controls remain accessible in both Home views.
- Suggestions prefill editable messages and never execute an action on click.
- Companion view retains the original anime artwork and local Three.js orb.
- Corrected Chromium viewport geometry after a prepared hidden orb is revealed.
- Preserved emergency stop, confirmation policy, shared/secure modes and runtime behavior.
- Screenshots were rendered in the application using a test controller.

# Studio UI revision

- Rebuilt Home hierarchy and removed duplicated runtime panels and capability cards from Home.
- Neutral charcoal surfaces, restrained typography, solid action buttons, simpler navigation.
- Composer remains outside the scroll area; verified at 1440×900 and 1024×720.
- Selectable local Three.js orb alongside existing male/female artwork.
- ResizeObserver and bounded renderer dimensions support hidden-to-visible scene transitions.
- Home renderer shuts down when the desktop closes; hidden scenes pause through existing lifecycle events.
- Emergency stop disables Home microphone and command-entry controls until reset.
- Existing runtime, shared/secure modes and tool policy are retained.

# Shared-speaker / anime restoration update

This revision supersedes the previous default procedural-character presentation.
- Original anime artwork is the default; optional rigged VRM mode remains explicit.
- Restored automatic voice-interaction orb, enabled by default and by shared launcher.
- Desktop background speech preload and one transcriber reused across Start/Stop.
- Explicit shared-microphone sessions skip speaker inference and expose selected local tools,
  without owner impersonation or private-memory access. Secure mode remains fail-closed.
- Local confirmation binds to the original shared session; no forged owner approval.
- Model setup lists installed Ollama models, tests the actual planner, then saves a selected
  model name with an .env backup. Last provider errors are retained in Diagnostics.
- Added greeting variants, lock-screen routing, and common volume phrases.
- INSTALL_UPDATE.cmd and START_ASHER_SHARED.cmd simplify deployment into the existing venv.

See START_HERE.md for current run instructions and limitations.
Windows performance and real microphone/voice/action execution have not been measured here.

---

# Previous release notes (historical)

# ASHER enhanced desktop release — 17 September 2026

## Implemented

- Enabled the existing PySide6/WebEngine companion architecture with two original articulated 3D humanoids. Existing orb mode and image fallback remain.
- Added missing Three.js loader utilities, retained licenses, fixed asynchronous QWebChannel initial state, hidden-view sizing, duplicate animation-loop risk, pause/resume, and character fallback handling.
- Added a restrained slate/teal presentation layer, readable status colors, focus outlines, shorter navigation labels, and responsive header sizing.
- Connected output speech to the character mouth independently of microphone RMS. SAPI uses word callbacks; WAV playback uses an amplitude envelope. Stop/completion clear the mouth signal.
- Fixed male voice selection accidentally matching the substring inside “female”. Appearance and voice settings remain independent.
- Added application emergency shortcut Ctrl+Shift+Space and closed the new timers/rendering resources on window close.
- Added a read-only system-clock tool and deterministic date/time routing available to guest conversation without granting private-tool access.
- Fixed VoiceGuard debug logging disrupting the post-inference binding regression. Preserved identity checks, registry rechecks, guest degradation and calibrated thresholds.
- Added model preload before standby, configurable wake endpoint silence, and bounded timing statistics exposed in Diagnostics. Existing command endpointing remains.
- Added guarded streaming WakeNet loading, sliding windows, two-hit detection, cooldown, and deployment-artifact checks. Existing invalid legacy bindings cannot be bypassed.
- Added mixed-session recording with manual playback review and immutable raw takes, V2 training, validation-only threshold selection, separate final evaluation and deployment gates. V1 is retained.
- Added same-session recent dialogue for on-device planners. It is excluded from remote provider requests. Text emotional guidance now shapes the model response instead of discarding it; the generic reassurance is used only when the planner is unavailable.
- Added read-only preflight, existing-project upgrade with backup, fresh setup, and launchers.

## Verification performed

- 315 automated tests passed with PySide6/WebEngine available in Linux, including existing authentication/lifecycle/wake-binding checks and new clock, playback, artifact-integrity and dialogue regressions.
- UI was rendered and visually inspected at 1500×930 and 1120×720. Both character models loaded; the renderer received a simulated playback envelope, changed character, paused and cleared the signal. Screenshots are in `docs/assets/release-*.png`; these are interface previews, not recordings of real microphone conversations.
- A CPU synthetic-data smoke run exercised one training epoch, separate final evaluation, rejection of an insufficient evaluation, actual model loading, streaming cadence/cooldown, and changed-checkpoint rejection. Synthetic data/results are **not included as a usable model and are not evidence of wake accuracy**.
- Python modules compile. Windows scripts were reviewed but could not be executed on Windows here.

Linux offscreen rendering emitted graphics/profile warnings during hidden view startup and test teardown. The final surfaces rendered; this does not replace a real Windows graphics-driver check.

## What remains unverified or unfinished

- Personal wake performance, continuous positive-stream recall, VoiceGuard rejection diagnosis and replay resistance require the user's data/hardware.
- No trained WakeNet checkpoint or personal ECAPA classifier is supplied by this release. The code archive did not include them.
- Natural-language quality depends on an installed local language model or an explicitly enabled API provider. No model is bundled.
- Mouth motion is approximate output-driven articulation, not viseme/phoneme alignment. Built-in characters are stylized geometry; custom VRM assets remain optional.
- Full-duplex spoken interruption/echo cancellation, trained emotion recognition, OCR and new gesture classification remain future work.
- Windows Hello, SAPI device voices, real desktop actions, microphone timing, CUDA contention, restart recovery and a sustained live session require acceptance testing on the Windows laptop.

This package is an enhanced, tested development release, not a finished or production-certified multimodal assistant. Existing safety and privacy boundaries remain authoritative.
# P04 semantic UIA slice (2026-11-05)

- Added opt-in exact application/window/control profiles and bounded UIA inspection
  and checkbox Toggle tools through the existing registry/device-auth policy.
- Independent observations determine outcomes; foreground/process/desktop guards,
  password-subtree exclusion and worker cancellation fail closed. No UIA keyboard
  or coordinate fallback and no mutation auto-retry.
- Native disposable WPF demo passed across window/control movement and label
  changes; duplicate and disabled controls were refused. Actual OS DPI and live
  secure/elevated-desktop qualification remain pending. See `UIA_P04.md` and
  `roadmap/handoffs/P04.md` for scope, commands and proof.


# P05 Playwright browser operator and owner handoff (2026-11-05)

- Added dedicated Playwright Python browser operator tools (`web.open`, `web.act`, `web.download`, `web.inspect`, `web.verify`, `web.screenshot`, `web.close`) while preserving existing `browser.search` and `browser.navigate`.
- Implemented strict domain allowlist (`ASHER_BROWSER_ALLOWED_DOMAINS`) with embedded credential rejection, protocol guards (HTTP/HTTPS only), and scoped file download path confinement.
- Added semantic locator resolution (`role`, `label`, `test_id`, `text`, `placeholder`), bounded waits, and independent DOM postcondition re-read verification on saved records.
- Added automated checkpoint detection for CAPTCHA, Login, MFA, and Cloudflare bot blocks, pausing automation cleanly for owner handoff without secret scraping or bypass attempts. Added `resume_paused` support to `AgentLoop` and `CompanionController`.
- Added deterministic local HTTP test fixture (`asher/testing/web_fixture.py`) with multi-step forms, delayed elements, file downloads, and simulated checkpoints.
- All 20 new browser operator tests and 543 full regression tests passed on Windows (exit 0) with zero orphaned Chromium processes.
