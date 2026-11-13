"""ASHER companion view presentation and UI wiring."""
from __future__ import annotations
from asher.core.redaction import redact_mapping, redact_text
import json
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from asher.core.state import AssistantState
from asher.ui.controller import DesktopSettings, PendingAction
from asher.ui.orb_widget import visual_for_state
from asher.ui.web_orb_widget import CompanionOrbHost
from typing import Any
from .base_page import _label

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class CompanionModePage(QWidget):
    """Minimal immersive scene shown only during an active voice interaction.

    Workspace owns history, diagnostics and detailed runtime data. Companion
    mode intentionally keeps only the living ASHER visual, truthful state
    text, a tiny provider indicator and the always-available local Stop path.
    """

    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__()
        self.window = window
        self.setObjectName("companionMode")
        # QWidget style backgrounds are platform-dependent unless the
        # widget explicitly paints its Window role.  Match the cinematic
        # canvas exactly so the square orb widget can never be visible.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        companion_palette = self.palette()
        companion_palette.setColor(QPalette.ColorRole.Window, QColor("#02050B"))
        self.setPalette(companion_palette)
        self.setAutoFillBackground(True)
        root = QVBoxLayout(self)
        self.root_layout = root
        # Full-frame Companion canvas. Controls keep their own padding.
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(24, 16, 24, 8)
        self.brand = _label("ASHER", "companionBrand")
        top.addWidget(self.brand)
        top.addStretch()
        self.presence = _label("LOCAL", "companionTelemetry")
        top.addWidget(self.presence)
        self.privacy_badge = _label("Provider status", "privacyBadge")
        self.privacy_badge.setAccessibleName("Processing privacy status")
        self.privacy_badge.setWordWrap(False)
        top.addWidget(self.privacy_badge)
        gesture = QPushButton("GESTURES")
        gesture.setObjectName("companionGesture")
        gesture.setCheckable(True)
        gesture.setToolTip(
            "Enable local camera hand tracking for visual rotation and energy unfolding"
        )
        gesture.toggled.connect(self._toggle_gestures)
        self.gesture_button = gesture
        top.addWidget(gesture)
        cancel_task = QPushButton("Stop")
        cancel_task.setObjectName("companionStop")
        cancel_task.setToolTip("Cancel current request and speech (Esc)")
        cancel_task.clicked.connect(window.stop_current_task)
        self.cancel_task_button = cancel_task
        top.addWidget(cancel_task)
        stop = QPushButton("STOP")
        stop.setObjectName("companionStop")
        stop.setToolTip("Emergency stop — cancel the active ASHER plan and voice output")
        stop.setMinimumWidth(74)
        stop.clicked.connect(window.emergency_stop)
        self.stop_button = stop
        top.addWidget(stop)
        self.top_layout = top
        root.addLayout(top)

        self.orb = CompanionOrbHost(self)
        self.orb.set_overlay_text("LISTENING", "")
        self.orb.rendererChanged.connect(self._renderer_changed)
        self.orb.gestureStateChanged.connect(self._gesture_state_changed)
        self._renderer_changed(
            self.orb.uses_webgl,
            self.orb.renderer_error or "Local WebGL renderer is starting",
        )
        if hasattr(self.orb, "hud_bridge"):
            self.orb.hud_bridge.register_handler(
                "toggle_mic",
                lambda _p: self.window.toggle_listening() if hasattr(self.window, "toggle_listening") else None,
            )
            self.orb.hud_bridge.register_handler(
                "toggle_workspace",
                lambda _p: self.window._set_companion_mode(False) if hasattr(self.window, "_set_companion_mode") else None,
            )
            self.orb.hud_bridge.register_handler(
                "exit_command_center",
                lambda _p: self.window._set_companion_mode(False) if hasattr(self.window, "_set_companion_mode") else None,
            )
            self.orb.hud_bridge.register_handler(
                "emergency_stop",
                lambda _p: self.window.emergency_stop() if hasattr(self.window, "emergency_stop") else None,
            )
            self.orb.hud_bridge.register_handler(
                "pause_task",
                lambda _p: self.window.pause_current_task() if hasattr(self.window, "pause_current_task") else None,
            )
            self.orb.hud_bridge.register_handler(
                "toggle_fullscreen",
                lambda _p: self.window._toggle_companion_fullscreen() if hasattr(self.window, "_toggle_companion_fullscreen") else None,
            )
            self.orb.hud_bridge.register_handler(
                "toggle_display_mode",
                lambda _p: self.window._toggle_companion_fullscreen() if hasattr(self.window, "_toggle_companion_fullscreen") else None,
            )
            self.orb.hud_bridge.register_handler(
                "minimize",
                lambda _p: self.window.showMinimized() if hasattr(self.window, "showMinimized") else None,
            )
            def _handle_settings(_p: str) -> None:
                self.window._set_companion_mode(False)
                if hasattr(self.window, "select_page"):
                    self.window.select_page("Settings")

            def _handle_chat(_p: str) -> None:
                self.window._set_companion_mode(False)
                if hasattr(self.window, "select_page"):
                    self.window.select_page("Home")

            def _handle_nav(route: str) -> None:
                clean = str(route or "home").lower().strip()
                self.window._set_companion_mode(False)
                if not hasattr(self.window, "select_page"):
                    return
                if clean == "home":
                    self.window.select_page("Home")
                elif clean == "code":
                    self.window.select_page("Conversation")
                elif clean in ("layers", "activity"):
                    self.window.select_page("Activity")
                elif clean in ("brain", "memory"):
                    self.window.select_page("Memory")
                elif clean in ("metrics", "diagnostics"):
                    self.window.select_page("Diagnostics")
                elif clean in ("folder", "projects"):
                    self.window.select_page("Activity")
                elif clean in ("tools", "settings"):
                    self.window.select_page("Settings")
                else:
                    self.window.select_page("Home")

            def _handle_notifications(_p: str) -> None:
                self.window._set_companion_mode(False)
                if hasattr(self.window, "select_page"):
                    self.window.select_page("Activity")

            def _handle_audio_wave(_p: str) -> None:
                controller = getattr(self.window, "controller", None)
                if controller is not None and hasattr(controller, "toggle_listening"):
                    try:
                        controller.toggle_listening()
                    except Exception:
                        pass

            def _handle_capabilities(_p: str) -> None:
                self.window._set_companion_mode(False)
                if hasattr(self.window, "select_page"):
                    self.window.select_page("Diagnostics")

            self.orb.hud_bridge.register_handler("settings", _handle_settings)
            self.orb.hud_bridge.register_handler("open_settings", _handle_settings)
            self.orb.hud_bridge.register_handler("focus_text_chat", _handle_chat)
            self.orb.hud_bridge.register_handler("submit_text", self.window.submit_text_from)
            self.orb.hud_bridge.register_handler("open_notifications", _handle_notifications)
            self.orb.hud_bridge.register_handler("toggle_audio_wave", _handle_audio_wave)
            self.orb.hud_bridge.register_handler("open_capabilities", _handle_capabilities)
            self.orb.hud_bridge.register_handler("navigate", _handle_nav)
            self.orb.hud_bridge.register_handler("nav_home", lambda _p: _handle_nav("home"))
            self.orb.hud_bridge.register_handler("nav_code", lambda _p: _handle_nav("code"))
            self.orb.hud_bridge.register_handler("nav_layers", lambda _p: _handle_nav("layers"))
            self.orb.hud_bridge.register_handler("nav_brain", lambda _p: _handle_nav("brain"))
            self.orb.hud_bridge.register_handler("nav_metrics", lambda _p: _handle_nav("metrics"))
            self.orb.hud_bridge.register_handler("nav_folder", lambda _p: _handle_nav("folder"))
            self.orb.hud_bridge.register_handler("nav_tools", lambda _p: _handle_nav("tools"))
        root.addWidget(self.orb, 1)

        # Hidden compatibility labels keep real state/message text available
        # to accessibility/smoke tests without cluttering the immersive view.
        self.state = _label("STANDBY", "companionState")
        self.message = _label("Say “Hey Asher”", "companionMessage")
        self.state.setVisible(False)
        self.message.setVisible(False)
        root.addWidget(self.state)
        root.addWidget(self.message)

        self.confirm = QFrame()
        self.confirm.setObjectName("companionConfirm")
        self.confirm.setMaximumWidth(760)
        confirm_layout = QVBoxLayout(self.confirm)
        confirm_layout.setContentsMargins(18, 12, 18, 12)
        confirm_layout.setSpacing(8)
        self.confirm_summary = _label("", "companionMessage")
        self.confirm_summary.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        confirm_layout.addWidget(self.confirm_summary)
        self.confirm_preview_label = _label("EXACT PREVIEW", "companionTelemetry")
        self.confirm_preview_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        confirm_layout.addWidget(self.confirm_preview_label)
        self.confirm_preview = QPlainTextEdit()
        self.confirm_preview.setAccessibleName('Action effect preview')
        self.confirm_preview.setAccessibleDescription('Read the proposed changes before approving or rejecting this action.')
        self.confirm_preview.setObjectName("companionPreview")
        self.confirm_preview.setReadOnly(True)
        self.confirm_preview.setAccessibleName("Exact pending action preview")
        self.confirm_preview.setMinimumHeight(96)
        self.confirm_preview.setMaximumHeight(150)
        confirm_layout.addWidget(self.confirm_preview)
        self.confirm_arguments = QPlainTextEdit()
        self.confirm_arguments.setReadOnly(True)
        self.confirm_arguments.setMaximumHeight(90)
        self.confirm_arguments.setAccessibleName("Exact confirmation arguments and target paths")
        self.confirm_arguments.setAccessibleDescription("Complete, session-bound tool arguments. Review before approving a sensitive action.")
        confirm_layout.addWidget(self.confirm_arguments)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(window.reject_pending)
        approve = QPushButton("Approve")
        approve.setObjectName("primary")
        approve.clicked.connect(window.approve_pending)
        self.cancel_button = cancel
        actions.addWidget(cancel)
        actions.addWidget(approve)
        actions.addStretch()
        confirm_layout.addLayout(actions)
        self.confirm.setVisible(False)
        root.addWidget(self.confirm, 0, Qt.AlignmentFlag.AlignHCenter)
        QTimer.singleShot(0, self._fit_orb_to_viewport)

    def _renderer_changed(self, webgl_active: bool, detail: str) -> None:
        self.gesture_button.setEnabled(bool(webgl_active))
        self.gesture_button.setToolTip(str(detail or "Local WebGL renderer"))
        if not webgl_active and self.gesture_button.isChecked():
            self.gesture_button.setChecked(False)

        # In WebGL mode, the cinematic HUD provides its own canopy arch,
        # header, window buttons, and controls directly on the canvas.
        if webgl_active:
            self.brand.setVisible(False)
            self.presence.setVisible(False)
            self.privacy_badge.setVisible(False)
            self.gesture_button.setVisible(False)
            self.cancel_task_button.setVisible(False)
            self.stop_button.setVisible(False)
            self.top_layout.setContentsMargins(0, 0, 0, 0)
        else:
            self.brand.setVisible(True)
            self.presence.setVisible(True)
            self.privacy_badge.setVisible(True)
            self.gesture_button.setVisible(True)
            self.cancel_task_button.setVisible(True)
            self.stop_button.setVisible(True)
            self.top_layout.setContentsMargins(24, 16, 24, 8)

    def _toggle_gestures(self, enabled: bool) -> None:
        applied = self.orb.set_gesture_enabled(bool(enabled))
        if applied != bool(enabled):
            self.gesture_button.setChecked(applied)
        self.gesture_button.setText("GESTURES ON" if applied else "GESTURES")

    def _gesture_state_changed(self, enabled: bool, detail: str) -> None:
        if self.gesture_button.isChecked() != bool(enabled):
            self.gesture_button.setChecked(bool(enabled))
        self.gesture_button.setText("GESTURES ON" if enabled else "GESTURES")
        if detail:
            self.gesture_button.setToolTip(str(detail))

    def _fit_orb_to_viewport(self) -> int:
        """Keep WebGL fluid and report the usable viewport short edge."""

        top_height = max(
            self.brand.sizeHint().height(),
            self.stop_button.sizeHint().height(),
        )
        confirmation_height = (
            self.confirm.sizeHint().height() if not self.confirm.isHidden() else 0
        )
        available_width = max(1, self.width())
        available_height = max(
            1,
            self.height() - top_height - confirmation_height - 24,
        )
        self.orb.setMinimumSize(1, 1)
        self.orb.setMaximumSize(16777215, 16777215)
        self.orb.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.orb.resize(available_width, available_height)
        self.orb.updateGeometry()
        if hasattr(self.orb, "_sync_web_viewport"):
            QTimer.singleShot(60, self.orb._sync_web_viewport)
        return min(available_width, available_height)

    def showEvent(self, event: Any) -> None:  # noqa: N802
        super().showEvent(event)
        self._fit_orb_to_viewport()
        if hasattr(self.orb, "_sync_web_viewport"):
            self.orb._sync_web_viewport()

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt callback
        super().resizeEvent(event)
        self._fit_orb_to_viewport()

    def set_state_event(self, event: Any) -> None:
        state = getattr(event, "state", None)
        if isinstance(state, AssistantState):
            self.orb.set_state(state)
            self.state.setText(state.value.upper().replace("_", " "))
        message = str(getattr(event, "message", "") or "").strip()
        if message:
            self.message.setText(message)
        self.orb.set_overlay_text(self.state.text(), self.message.text())

    def refresh_status(self, status: Any) -> None:
        self.orb.set_state(status.state)
        microphone_level = (
            getattr(status, "microphone_level", 0.0)
            if status.microphone_active
            else 0.0
        )
        self.orb.set_audio_level(microphone_level)
        state_text = status.state.value.upper().replace("_", " ")
        message = status.message or visual_for_state(status.state).label
        self.state.setText(state_text)
        self.message.setText(message)
        self.orb.set_overlay_text(state_text, message)
        self.presence.setText("LOCAL" if status.offline else "LOCAL + API")
        if status.emergency_stopped:
            self.presence.setText("STOPPED")
        if hasattr(self.orb, "hud_bridge"):
            voice_status = "Active" if status.microphone_active else "Standby"
            privacy_label = self.privacy_badge.text() if hasattr(self, "privacy_badge") else ("LOCAL ONLY" if status.offline else "LOCAL + API")

            reasoning_mode = getattr(status, "reasoning_mode", "")
            cloud_configured = bool(getattr(status, "cloud_provider_configured", False) or getattr(status, "api_configured", False))
            if status.offline or reasoning_mode == "offline_only":
                cloud_status = "Configured (Offline)" if cloud_configured else "Disabled (Local only)"
            elif getattr(status, "api_configured", False) or (cloud_configured and not status.offline):
                cloud_status = "Configured (Online allowed)"
            else:
                cloud_status = "Not Configured"

            if status.emergency_stopped:
                local_status = "Stopped"
                windows_status = "Blocked"
                supervisor_status = "Blocked"
            elif status.state == AssistantState.LOCKED or not getattr(status, "owner_session_active", True):
                local_status = "Locked"
                windows_status = "Locked"
                supervisor_status = "Locked"
            else:
                route = getattr(status, 'last_reasoning_route', None)
                local_status = "Responded" if route and getattr(route, 'local', False) and getattr(route, 'provider', '') == 'ollama' and getattr(route, 'status', '') == 'used' else "Not checked"
                windows_status = "Ready"
                supervisor_status = "Active" if getattr(status, "busy", False) else "Idle"

            self.orb.hud_bridge.push_system_core(
                local_engine=local_status,
                cloud_engine=cloud_status,
                voice=voice_status,
                windows=windows_status,
                supervisor=supervisor_status,
            )
            self.orb.hud_bridge.push_privacy(privacy_label)
            controller = getattr(self.window, "controller", None)
            if controller is not None and hasattr(controller, "live_steps"):
                raw_steps = controller.live_steps()
                req_id = getattr(status, 'request_id', '')
                if req_id:
                    raw_steps = tuple(s for s in raw_steps if getattr(s, 'request_id', '') in {'', req_id})
                if raw_steps:
                    steps_data = [
                        {
                            "title": getattr(s, "description", getattr(s, "title", "Step")),
                            "status": getattr(s, "status", "pending"),
                            "detail": getattr(s, "detail", ""),
                        }
                        for s in raw_steps
                    ]
                    completed_count = sum(
                        1 for s in raw_steps if str(getattr(s, "status", "")).lower() in ("done", "verified")
                    )
                    total = len(raw_steps)
                    pct = int(100 * completed_count / total) if total > 0 else 0
                    req_id = getattr(status, "request_id", "")
                    statuses = {str(getattr(s, 'status', '')).lower() for s in raw_steps}
                    if statuses & {'failed', 'error'}:
                        task_title = 'Task failed'
                    elif 'cancelled' in statuses:
                        task_title = 'Task cancelled'
                    elif statuses & {'paused', 'waiting_owner', 'awaiting_confirmation'}:
                        task_title = 'Task paused / awaiting approval'
                    elif getattr(status, "busy", False):
                        task_title = f"Task: {req_id[:16]}" if req_id else "Active Execution"
                    elif statuses <= {'verified'}:
                        task_title = 'Task verified'
                    elif raw_steps:
                        task_title = 'Task history — check outcome'
                    else:
                        task_title = "No Active Task"
                    self.orb.hud_bridge.push_active_task(task_title, "--:--", steps_data, pct)
                else:
                    self.orb.hud_bridge.push_active_task("No Active Task", "--:--", [], 0)

    def refresh_settings(self, settings: DesktopSettings) -> None:
        self.orb.set_low_resource_mode(settings.low_resource_mode)
        self.gesture_button.setEnabled(not settings.low_resource_mode and self.orb.gestures_available)
        profile = str(settings.voice_profile or "default").replace("_", " ")
        self.presence.setToolTip(f"Voice: {profile}")

    def refresh_pending(self, pending: PendingAction | None) -> None:
        self.confirm.setVisible(pending is not None)
        if pending is None:
            self.confirm_summary.setText("")
            self.confirm_preview.clear()
            self.confirm_arguments.clear()
            self._fit_orb_to_viewport()
            return
        self.confirm_arguments.setPlainText(json.dumps(redact_mapping(pending.arguments or pending.preview), indent=2, ensure_ascii=False))
        self.confirm_summary.setText(
            f"{redact_text(pending.action)} · {redact_text(pending.target)} · {redact_text(pending.effect)} · "
            f"{pending.risk.name.replace('_', ' ')}"
        )
        # Render the complete preview as plain text so message/body fields
        # remain visible and selectable without interpreting user-provided
        # content as rich text or HTML.
        self.confirm_preview.setPlainText(
            json.dumps(redact_mapping(pending.preview), indent=2, ensure_ascii=False, sort_keys=True)
        )
        self._fit_orb_to_viewport()
