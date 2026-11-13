"""Regression test suite verifying Cinematic UI corrections (UI-01 through UI-12)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import MagicMock, patch

from asher.core.state import AssistantState
from asher.ui import is_available
from asher.ui.hud_telemetry import (
    ALLOWED_HUD_ACTIONS,
    AsherHudBridge,
    HudTelemetryPoller,
    WindowsCpuMeter,
    get_windows_gpu_percent,
    get_windows_ram_percent,
)

WEB_ORB_ROOT = Path(__file__).resolve().parent.parent / "asher" / "ui" / "web_orb"
WEB_ORB_INDEX = WEB_ORB_ROOT / "index.html"
WEB_ORB_BRIDGE = WEB_ORB_ROOT / "bridge.js"
WEB_ORB_SCENE = WEB_ORB_ROOT / "ultron_exact" / "orbScene.js"


class CinematicUiSourceContractsTests(unittest.TestCase):
    """Test source code contracts for UI-01, UI-04, UI-06, UI-09, UI-10, UI-11."""

    def setUp(self) -> None:
        self.html = WEB_ORB_INDEX.read_text(encoding="utf-8")
        self.bridge_js = WEB_ORB_BRIDGE.read_text(encoding="utf-8")
        self.scene_js = WEB_ORB_SCENE.read_text(encoding="utf-8")

    def test_ui_01_truthful_default_hud_markup(self) -> None:
        """UI-01: Default markup starts in truthful idle/standby/empty state."""
        self.assertIn('id="hud-task-title">No Active Task<', self.html)
        self.assertIn('id="hud-task-timer">--:--<', self.html)
        self.assertIn('id="hud-task-progress-pct">--%<', self.html)
        self.assertIn('System idle — awaiting task', self.html)
        self.assertIn('No external agents currently active', self.html)
        self.assertIn('No recent activity recorded', self.html)
        self.assertIn('id="hud-core-local-status">Standby<', self.html)
        self.assertIn('id="hud-core-cloud-status">Disabled (Local only)<', self.html)
        self.assertIn('id="gauge-cpu-val">--%<', self.html)
        self.assertIn('id="gauge-ram-val">--%<', self.html)
        self.assertIn('id="gauge-gpu-val">N/A<', self.html)
        self.assertIn('Ready — awaiting voice or text input.', self.html)
        # Staged dialogue must not be hardcoded in production markup
        self.assertNotIn("Implementing the UI revamp now", self.html)

    def test_ui_04_pedestal_and_orb_framing(self) -> None:
        """UI-04: Pedestal is raised and orb group elevated for center framing."""
        self.assertIn("pedestalGroup.position.y = -1.65;", self.scene_js)
        self.assertIn("orbGroup.position.y = 0.12;", self.scene_js)
        # Volumetric 3D tube ribbons
        self.assertIn("THREE.TubeGeometry", self.scene_js)
        self.assertIn("THREE.CatmullRomCurve3", self.scene_js)

    def test_ui_06_truthful_state_and_audio_envelopes(self) -> None:
        """UI-06: Audio envelopes reach 3D scene and speech waves dynamically."""
        self.assertIn("renderer.setAudioLevel(value)", self.bridge_js)
        self.assertIn("setAudioLevel", self.scene_js)
        self.assertIn("updateAssistantStateUI(value)", self.bridge_js)
        # Floating audio annotation is hidden when idle
        self.assertIn('id="hud-ann-audio" style="display: none;"', self.html)

    def test_ui_09_accessibility_and_reduced_motion(self) -> None:
        """UI-09: Semantic keyboard roles, aria-labels, and reduced-motion rules."""
        self.assertIn('role="button"', self.html)
        self.assertIn('tabindex="0"', self.html)
        self.assertIn('aria-label="Home Workspace"', self.html)
        self.assertIn('aria-label="Emergency Stop"', self.html)
        self.assertIn('@media (prefers-reduced-motion: reduce)', self.html)
        self.assertIn('body.reduced-motion', self.html)
        self.assertIn('document.body.classList.toggle("reduced-motion"', self.bridge_js)

    def test_ui_10_webgl_context_loss_handling(self) -> None:
        """UI-10: WebGL context loss is listened for and reported."""
        self.assertIn('"webglcontextlost"', self.scene_js)
        self.assertIn('"webglcontextrestored"', self.scene_js)
        self.assertIn('rendererError("WebGL context lost")', self.scene_js)

    def test_ui_11_explicit_postprocessing_disposal(self) -> None:
        """UI-11: Explicit disposal of bloom pass and composer passes."""
        self.assertIn("bloom.dispose()", self.scene_js)
        self.assertIn("composer.passes", self.scene_js)
        self.assertIn("removeEventListener(\"webglcontextlost\"", self.scene_js)


class CinematicTelemetryAndBridgeTests(unittest.TestCase):
    """Test telemetry collection safety and bridge security (UI-05, UI-08)."""

    def test_ui_05_ram_percent_never_fabricates_fake_numbers(self) -> None:
        """UI-05: Non-NT or failed RAM queries return None, never a fake 45%."""
        with patch("os.name", "posix"):
            self.assertIsNone(get_windows_ram_percent())

    def test_ui_05_gpu_percent_never_fabricates_zero(self) -> None:
        """UI-05: Missing or failed nvidia-smi returns None, never 0%."""
        with patch("shutil.which", return_value=None):
            self.assertIsNone(get_windows_gpu_percent())

    def test_ui_05_cpu_meter_is_instance_bound_and_truthful(self) -> None:
        """UI-05: First sample returns None (baseline recorded) rather than fake 12%."""
        meter1 = WindowsCpuMeter()
        meter2 = WindowsCpuMeter()
        # Non-NT environment
        with patch("os.name", "posix"):
            self.assertIsNone(meter1.get_cpu_percent())
            self.assertIsNone(meter2.get_cpu_percent())

    def test_ui_08_bridge_rejects_unwhitelisted_actions(self) -> None:
        """UI-08 / R6: Bridge drops unwhitelisted actions without dispatching or leaking secret names to log."""
        import io
        import logging
        from asher.ui import hud_telemetry as h

        bridge = AsherHudBridge()
        dispatched: list[str] = []
        bridge.actionTriggered.connect(lambda a, _p: dispatched.append(a))

        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        h.logger.addHandler(handler)
        try:
            bridge.hudAction("password=synthetic-only", "rm -rf /")
            self.assertEqual(dispatched, [])
            # Secret action name must not appear verbatim in log
            self.assertNotIn("password=synthetic-only", stream.getvalue())
            self.assertIn("unapproved action name", stream.getvalue())
        finally:
            h.logger.removeHandler(handler)

    def test_ui_08_bridge_rejects_oversized_payloads(self) -> None:
        """UI-08: Bridge drops oversized payloads."""
        bridge = AsherHudBridge()
        dispatched: list[str] = []
        bridge.actionTriggered.connect(lambda a, _p: dispatched.append(a))
        oversized = "a" * 300
        bridge.hudAction("toggle_mic", oversized)
        self.assertEqual(dispatched, [])

    def test_ui_08_bridge_accepts_whitelisted_actions(self) -> None:
        """UI-08: Allowed actions dispatch safely."""
        bridge = AsherHudBridge()
        dispatched: list[str] = []
        bridge.actionTriggered.connect(lambda a, _p: dispatched.append(a))
        for action in ("toggle_mic", "emergency_stop", "pause_task", "toggle_workspace"):
            bridge.hudAction(action, "")
        self.assertEqual(dispatched, ["toggle_mic", "emergency_stop", "pause_task", "toggle_workspace"])


@unittest.skipUnless(is_available(), "PySide6 is required for Qt-based UI regression tests")
class CinematicPresentationAndWindowTests(unittest.TestCase):
    """Test manual companion persistence and control wiring (UI-02, UI-03, UI-07)."""

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication(["asher-cinematic-corrections-test"])

    def test_ui_02_manual_companion_mode_persists_across_idle_status_ticks(self) -> None:
        """UI-02: Clicking COMMAND CENTER with mic off survives 500ms status refresh."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        from dataclasses import replace

        controller = _controller()
        window = AsherMainWindow(controller)
        window.show()
        self.app.processEvents()

        # Enter manually with mic off
        window._set_companion_mode(True, manual=True)
        self.assertTrue(window._manual_companion_mode)
        self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)

        # Trigger status refresh with mic off and STANDBY state
        standby_status = replace(controller.status(), state=AssistantState.STANDBY, microphone_active=False)
        with patch.object(controller, "status", return_value=standby_status):
            for _ in range(5):
                window._refresh_status()
                self.app.processEvents()

        # Must REMAIN in companion mode!
        self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)
        self.assertTrue(window._manual_companion_mode)

        # Exiting companion mode clears manual flag and restores workspace
        window._set_companion_mode(False)
        self.assertFalse(window._manual_companion_mode)
        self.assertIs(window.mode_stack.currentWidget(), window.workspace)
        window.close()

    def test_ui_02_f11_toggles_between_workspace_and_companion(self) -> None:
        """UI-02: F11 from workspace enters companion mode; F11 again leaves fullscreen."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow

        window = AsherMainWindow(_controller())
        window.show()
        self.app.processEvents()
        self.assertIs(window.mode_stack.currentWidget(), window.workspace)

        # Press F11 from workspace -> enters companion mode
        handled = window._toggle_companion_fullscreen()
        self.assertTrue(handled)
        self.app.processEvents()
        self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)
        self.assertTrue(window._manual_companion_mode)
        window.close()

    def test_ui_02_esc_in_windowed_companion_mode_returns_to_workspace(self) -> None:
        """UI-02: Esc in windowed companion mode returns cleanly to workspace."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow

        window = AsherMainWindow(_controller())
        window.show()
        self.app.processEvents()

        window._set_companion_mode(True, manual=True)
        self.app.processEvents()
        self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)

        # Ensure window is not fullscreen (windowed companion mode)
        window._leave_companion_fullscreen()
        self.app.processEvents()
        self.assertFalse(window.isFullScreen())

        # Press Esc
        window._handle_esc_key()
        self.app.processEvents()
        self.assertIs(window.mode_stack.currentWidget(), window.workspace)
        window.close()

    def test_ui_03_pause_task_does_not_cancel_task(self) -> None:
        """UI-03: Pause task does not dispatch cancellation to stop_current_task."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow

        window = AsherMainWindow(_controller())
        page = window.companion_mode

        with patch.object(window, "stop_current_task") as mock_stop:
            with patch.object(window, "pause_current_task") as mock_pause:
                page.orb.hud_bridge.hudAction("pause_task", "")
                mock_stop.assert_not_called()
                mock_pause.assert_called_once()
        window.close()

    def test_ui_03_navigation_actions_switch_workspace_views(self) -> None:
        """UI-03: Nav rail actions switch to the corresponding workspace page."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow

        window = AsherMainWindow(_controller())
        page = window.companion_mode

        window._set_companion_mode(True, manual=True)
        self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)

        # Navigate to Code
        page.orb.hud_bridge.hudAction("navigate", "code")
        self.assertIs(window.mode_stack.currentWidget(), window.workspace)
        self.assertIs(window.stack.currentWidget(), window.conversation_page)

        # Re-enter and navigate to Settings
        window._set_companion_mode(True, manual=True)
        page.orb.hud_bridge.hudAction("settings", "")
        self.assertIs(window.mode_stack.currentWidget(), window.workspace)
        self.assertIs(window.stack.currentWidget(), window.settings_page)
        window.close()

    def test_ui_07_telemetry_poller_suspends_when_hidden_and_resumes(self) -> None:
        """UI-07: Telemetry poller stops on widget hide/fallback and resumes on show."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow

        window = AsherMainWindow(_controller())
        host = window.companion_mode.orb
        poller = host._hud_poller

        host.show()
        self.app.processEvents()
        # While web is ready, poller should be active
        host._activate_webgl()
        self.assertTrue(poller.is_running)

        # Fallback activation stops poller
        host._activate_fallback("synthetic test error")
        self.assertFalse(poller.is_running)

        # Shutdown cleans up executor
        host.shutdown()
        self.assertFalse(poller.is_running)
        window.close()

    def test_r1_handshake_canonical_and_alias_names(self) -> None:
        """Use one object ID per QObject so signal updates reach its JS proxy."""
        from asher.ui.web_orb_widget import CompanionOrbHost

        host = CompanionOrbHost()
        try:
            host.prewarm()
            registered = host._channel.registeredObjects()
            self.assertIn("asherBridge", registered)
            self.assertNotIn("bridge", registered)
            self.assertIn("asherHud", registered)
            self.assertNotIn("hud", registered)
        finally:
            host.shutdown()
            host.close()

    def test_r2_no_inner_html_injection(self) -> None:
        """R2: Agent and activity updates use textContent rather than innerHTML interpolation."""
        bridge_js = WEB_ORB_BRIDGE.read_text(encoding="utf-8")
        # Ensure safeText is not interpolated directly into innerHTML
        self.assertNotIn("${safeText(ag.name", bridge_js)
        self.assertNotIn("${safeText(item.title", bridge_js)
        self.assertIn("nameSpan.textContent = nameClean", bridge_js)
        self.assertIn("titleSpan.textContent = safeText(item.title", bridge_js)

    def test_r3_canonical_steps_and_status_core(self) -> None:
        """R3: Canonical 'verified' counts as completed; offline locked core reports truthfully."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        from asher.ui.controller import LiveStep
        from dataclasses import replace

        controller = _controller()
        window = AsherMainWindow(controller)
        try:
            status = replace(
                controller.status(),
                offline=True,
                api_configured=False,
                cloud_provider_configured=True,
                reasoning_mode="offline_only",
                state=AssistantState.LOCKED,
                owner_session_active=False,
            )
            controller.live_steps = lambda: (
                LiveStep("step-1", "Independent verification", "verified"),
                LiveStep("step-2", "Denied operation", "failed"),
            )

            core_events: list[dict] = []
            task_events: list[dict] = []
            window.companion_mode.orb.hud_bridge.systemCoreUpdated.connect(
                lambda v: core_events.append(json.loads(v))
            )
            window.companion_mode.orb.hud_bridge.activeTaskUpdated.connect(
                lambda v: task_events.append(json.loads(v))
            )

            window.companion_mode.refresh_status(status)

            self.assertTrue(len(core_events) > 0)
            core = core_events[-1]
            self.assertEqual(core["local_engine"], "Locked")
            self.assertEqual(core["cloud_engine"], "Configured (Offline)")
            self.assertEqual(core["windows"], "Locked")
            self.assertEqual(core["supervisor"], "Locked")

            self.assertTrue(len(task_events) > 0)
            task = task_events[-1]
            # 1 verified out of 2 total = 50%
            self.assertEqual(task["progress"], 50)
            self.assertEqual(len(task["steps"]), 2)
            self.assertEqual(task["steps"][0]["status"], "verified")
            self.assertEqual(task["steps"][1]["status"], "failed")
        finally:
            window.close()

    def test_r5_esc_two_step_return_contract(self) -> None:
        """R5: First ESC leaves fullscreen to windowed companion; second ESC returns to workspace."""
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow

        window = AsherMainWindow(_controller())
        try:
            window.show()
            window._toggle_companion_fullscreen()
            self.app.processEvents()
            self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)
            self.assertTrue(window.isFullScreen())

            # First Esc: leaves fullscreen but preserves companion mode
            window._handle_esc_key()
            self.app.processEvents()
            self.assertIs(window.mode_stack.currentWidget(), window.companion_mode)
            self.assertFalse(window.isFullScreen())

            # Second Esc: returns to workspace
            window._handle_esc_key()
            self.app.processEvents()
            self.assertIs(window.mode_stack.currentWidget(), window.workspace)
            self.assertFalse(window.isFullScreen())
        finally:
            window.close()

    def test_r7_exactly_once_disposal(self) -> None:
        """R7: Postprocessing disposal tracks disposed passes in a Set for exactly-once cleanup."""
        scene_js = WEB_ORB_SCENE.read_text(encoding="utf-8")
        self.assertIn("const disposedPasses = new Set();", scene_js)
        self.assertIn("!disposedPasses.has(pass)", scene_js)


if __name__ == "__main__":
    unittest.main()
