"""State events and audio presentation, driven by controller snapshots."""
from __future__ import annotations
import json
from PySide6.QtGui import QColor
from asher.core.state import AssistantState
from asher.ui.recovery import recovery_actions
from typing import Any


class PresentationMixin:
    """Controller-backed UI operations retained on the main window interface."""

    def _set_header_state_tone(
        self,
        state: AssistantState,
        *,
        emergency_stopped: bool = False,
        owner_session_active: bool = True,
        microphone_active: bool = False,
    ) -> None:
        if emergency_stopped or state in {
            AssistantState.ERROR,
            AssistantState.STOPPED,
        }:
            color = QColor("#ff3344")
        elif not owner_session_active or state in {
            AssistantState.LOCKED,
            AssistantState.AWAITING_CONFIRMATION,
        }:
            color = QColor("#ff9500")
        elif microphone_active or state in {
            AssistantState.WAKE_DETECTED,
            AssistantState.AUTHENTICATING,
            AssistantState.LISTENING,
            AssistantState.TRANSCRIBING,
            AssistantState.THINKING,
            AssistantState.EXECUTING,
            AssistantState.SPEAKING,
        }:
            color = QColor("#00e5ff")
        else:
            color = QColor("#00ff88")
        rim = color.lighter(145).name()
        self.header_state_dot.setStyleSheet(
            f"background: {color.name()}; border: 1px solid {rim}; border-radius: 4px;"
        )
        self.header_state_dot.setAccessibleDescription(
            state.value.replace("_", " ")
        )

    def _on_state_event(self, event: Any) -> None:
        """Apply real controller state on the Qt thread immediately."""

        accept = getattr(self.controller, 'is_request_current', None)
        if callable(accept) and not accept(getattr(event, 'request_id', ''),
                                          allow_cancelled=getattr(event, 'message', '') == 'Cancelled by user'):
            return
        self.home.set_state_event(event)
        self.companion_mode.set_state_event(event)
        state = getattr(event, "state", None)
        if isinstance(state, AssistantState):
            self.header_state.setText(state.value.upper().replace("_", " "))
            self.header_state.setStyleSheet("color: #ffb4b4;" if state == AssistantState.ERROR else "")
            self.header_message.setVisible(
                state == AssistantState.ERROR or not bool(self._compact_shell)
            )
            self._set_header_state_tone(state)
        message = str(getattr(event, "message", "") or "").strip()
        if message:
            self.header_message.setText(message)
        try:
            self.refresh_task_stop(self.controller.status())
        except Exception:
            pass
        if getattr(self.home, "web_chat", None) is not None:
            self.home.web_chat.report_error(message)
        try:
            self._sync_mode_for_status(self.controller.status())
            self._refresh_pending_views()
        except Exception:
            pass

    def _refresh_playback(self) -> None:
        if not self.isVisible():
            return
        try:
            status = self.controller.status()
            self.home.companion_host.set_playback_level(getattr(status, "playback_level", 0.0))
        except Exception:
            self.home.companion_host.set_playback_level(0.0)

    def _sync_audio_timer(self) -> None:
        """Run the high-rate presentation poll only while a mic is active."""

        if self._audio_poll_enabled:
            if not self._audio_timer.isActive():
                self._audio_timer.start()
            return
        self._audio_timer.stop()

    def _refresh_orb_audio(self) -> None:
        """Feed only the latest real microphone scalar to both orb views."""

        if not self._audio_poll_enabled:
            return
        try:
            status = self.controller.status()
        except Exception:
            self._audio_poll_enabled = False
            self.home.orb.set_audio_level(0.0)
            self.home.mic_meter.setValue(0)
            self.home.mic_status.setText("Microphone unavailable")
            if self.home.web_chat is not None:
                self.home.web_chat.publish(force=True)
            if hasattr(self.home, "waveform"):
                self.home.waveform.set_active(False)
                self.home.waveform.set_level(0.0)
            self.companion_mode.orb.set_audio_level(0.0)
            self._sync_audio_timer()
            return
        self._audio_poll_enabled = bool(status.microphone_active)
        self.refresh_task_stop(status)
        level = (
            getattr(status, "microphone_level", 0.0)
            if self._audio_poll_enabled
            else 0.0
        )
        from asher.ui.conversation_home import refresh_voice
        refresh_voice(self.home, status)
        if self.home.web_chat is not None:
            self.home.web_chat.publish(status)
        self.home.orb.set_audio_level(level)
        if hasattr(self.home, "waveform"):
            self.home.waveform.set_active(self._audio_poll_enabled)
            self.home.waveform.set_level(level)
        self.companion_mode.orb.set_audio_level(level)
        self._sync_audio_timer()

    def _refresh_status(self) -> None:
        try:
            status = self.controller.status()
        except Exception as error:
            self._show_error(f"Status unavailable: {error}")
            return
        self._audio_poll_enabled = bool(status.microphone_active)
        self.refresh_task_stop(status)
        if hasattr(self, "_audio_timer"):
            self._sync_audio_timer()
        state_text = status.state.value.upper().replace("_", " ")
        self.header_state.setText(state_text)
        self.header_state.setStyleSheet("color: #ffb4b4;" if status.state == AssistantState.ERROR else "")
        self.header_message.setText(status.message)
        self.header_message.setVisible(
            status.state == AssistantState.ERROR or not bool(self._compact_shell)
        )
        self._set_header_state_tone(
            status.state,
            emergency_stopped=bool(status.emergency_stopped),
            owner_session_active=bool(status.owner_session_active),
            microphone_active=bool(status.microphone_active),
        )
        from asher.ui.privacy import privacy_snapshot
        privacy = privacy_snapshot(status)
        self.privacy_badge.setText(privacy["label"])
        self.privacy_badge.setToolTip(privacy["description"])
        self.privacy_badge.setAccessibleDescription(privacy["description"])
        self.privacy_badge.setStyleSheet(
            f"color: {privacy['color']}; "
            "background: rgba(0, 229, 255, 0.08); "
            "border: 1px solid rgba(0, 229, 255, 0.40); "
            "border-radius: 12px; "
            "padding: 4px 12px; "
            "font-weight: 700; "
            "letter-spacing: 0.05em;"
        )
        self.header_offline.hide()
        self.companion_mode.privacy_badge.setText(privacy["label"])
        self.companion_mode.privacy_badge.setToolTip(privacy["description"])
        self.companion_mode.privacy_badge.setAccessibleDescription(privacy["description"])
        if status.offline:
            self.header_offline.setText("LOCAL MODE")
            self.header_offline.set_tone("#00e5ff")
            self.header_api.setText("API DISABLED")
            self.header_api.set_tone("#5c6a82")
        elif status.api_configured:
            self.header_offline.setText("HYBRID MODE")
            self.header_offline.set_tone("#00e5ff")
            self.header_api.setText("API CONFIGURED")
            self.header_api.set_tone("#00ff88")
        else:
            self.header_offline.setText("LOCAL MODE")
            self.header_offline.set_tone("#00e5ff")
            self.header_api.setText("API UNAVAILABLE")
            self.header_api.set_tone("#ff9500")
        self.header_session.setText(
            "SESSION ACTIVE" if status.owner_session_active else "SESSION EXPIRED"
        )
        self.header_api.hide()
        self.header_session.hide()
        self.header_session.set_tone(
            "#00ff88" if status.owner_session_active else "#ff9500"
        )
        self.reauthenticate_button.setEnabled(not status.owner_session_active)
        self.reauthenticate_button.setVisible(not status.owner_session_active)
        self.reset_stop_button.setVisible(status.emergency_stopped)
        self.emergency_stop_button.setEnabled(not status.emergency_stopped)
        self.home.refresh_status(status)
        self.home.home_status.setText(status.message)
        self.home.show_recovery_actions(recovery_actions("", status.message) if status.state == AssistantState.ERROR else ())
        turns = self.controller.conversation()
        self.home.refresh_chat(turns)
        if self.stack.currentWidget() is self.activity_page:
            self.activity_page.refresh(self.controller.audit_records(), turns, self.controller.live_steps())
        if self.home.web_chat is not None:
            self.home.web_chat.publish(status)
        self.companion_mode.refresh_status(status)
        self._sync_mode_for_status(status)
        try:
            self._refresh_pending_views()
        except Exception:
            # Status and emergency controls must remain live even if an
            # optional controller cannot enumerate confirmations.
            pass

    def _refresh_pending_views(self) -> None:
        pending = self.controller.pending_action()
        signature: object
        if pending is None:
            signature = None
        else:
            signature = (
                pending.confirmation_id,
                pending.action,
                pending.target,
                pending.effect,
                pending.risk,
                pending.expires_at,
                json.dumps(
                    dict(pending.preview),
                    ensure_ascii=False,
                    sort_keys=True,
                ),
            )
        if signature == self._pending_view_signature:
            return
        self._pending_view_signature = signature
        self.confirmation_page.refresh(pending)
        self.confirmation_page.refresh_history(self.controller.audit_records())
        self.companion_mode.refresh_pending(pending)
