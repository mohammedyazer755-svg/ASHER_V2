"""Thin ASHER desktop coordinator with import-safe optional Qt support."""
from __future__ import annotations
from collections.abc import Callable
from pathlib import Path
import sys
from typing import Any
from asher.core.cancellation import CancelledError
from asher.core.state import AssistantState
from asher.ui.controller import DesktopController, DesktopControllerProtocol, ConversationTurn
from asher.ui.release_theme import RELEASE_STYLE
from asher.ui.workers import FunctionWorker, QT_WORKERS_AVAILABLE
from asher.ui.companion_state import should_use_companion_mode

try:
    from PySide6.QtCore import QObject, QThreadPool, QTimer, Qt, Signal, QEvent
    from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QAction
    # QFileDialog remains exported for existing callers that patch its UI boundary.
    from PySide6.QtWidgets import QMainWindow, QWidget, QFileDialog, QPushButton, QSystemTrayIcon, QMenu, QStyle, QLineEdit
    QT_AVAILABLE = QT_WORKERS_AVAILABLE
except ImportError:
    QT_AVAILABLE = False

if not QT_AVAILABLE:
    class AsherMainWindow:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required for the ASHER desktop UI.")
else:
    from asher.ui.views import (
        WorkspaceMixin, CompanionPresentationMixin, PresentationMixin,
        MemoryActions, SafetyActions, SettingsActions, RecoveryActions,
    )
    from asher.ui.views.workspace import NAV_ITEMS

    class _StateSignalBridge(QObject):
        state_event = Signal(object)

    class AsherMainWindow(
        WorkspaceMixin,
        CompanionPresentationMixin,
        PresentationMixin,
        MemoryActions,
        SafetyActions,
        SettingsActions,
        RecoveryActions,
        QMainWindow,
    ):
        """Window lifecycle, routing, and worker dispatch; views own presentation."""

        def __init__(
            self,
            controller: DesktopControllerProtocol | None = None,
            *,
            parent: QWidget | None = None,
        ) -> None:
            super().__init__(parent)
            self.controller = controller or DesktopController()
            self._workers: set[FunctionWorker] = set()
            self._request_epoch = 0
            self._submit_busy = False
            self._nav_buttons: list[QPushButton] = []
            self._pages: dict[str, QWidget] = {}
            self._state_unsubscribe: Callable[[], None] | None = None
            self._pending_view_signature: object = object()
            self._state_bridge = _StateSignalBridge(self)
            self._state_bridge.state_event.connect(self._on_state_event)
            self._companion_fullscreen_active = False
            self._companion_restore_pending = False
            self._restore_maximized_after_companion = False
            self._restore_fullscreen_after_companion = False
            self._audio_poll_enabled = False
            self._compact_shell: bool | None = None
            self._sidebar_collapsed = False
            self._voice_mode = "hands_free"
            self._ptt_key_held = False
            getter = getattr(self.controller, "ui_preference", None)
            if callable(getter):
                try:
                    self._sidebar_collapsed = bool(getter("sidebar_collapsed"))
                except Exception:
                    pass
            self.setWindowTitle("ASHER — Private Windows voice assistant")
            resource_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
            icon_path = resource_root / "assets" / "asher.ico"
            if icon_path.is_file():
                self.setWindowIcon(QIcon(str(icon_path)))
            self.setMinimumSize(1120, 720)
            self.resize(1500, 900)
            self.setStyleSheet(RELEASE_STYLE)
            self._build_shell()
            from asher.ui.accessibility import AccessibilityPolicy
            self._accessibility = AccessibilityPolicy(self)
            QTimer.singleShot(0, self._sync_workspace_density)
            self._stop_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Space"), self)
            self._stop_shortcut.activated.connect(self.emergency_stop)
            self._fullscreen_shortcut = QShortcut(QKeySequence("F11"), self)
            self._fullscreen_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            self._fullscreen_shortcut.activated.connect(self._toggle_companion_fullscreen)
            self._windowed_shortcut = QShortcut(QKeySequence("Esc"), self)
            self._windowed_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            self._windowed_shortcut.activated.connect(self._handle_esc_key)
            subscribe = getattr(self.controller, "subscribe_state", None)
            if callable(subscribe):
                self._state_unsubscribe = subscribe(self._state_bridge.state_event.emit)
            self._refresh_views()
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._refresh_status)
            self._timer.start(500)
            self._playback_timer = QTimer(self)
            self._playback_timer.timeout.connect(self._refresh_playback)
            self._playback_timer.start(40)
            # Full status/view refresh remains deliberately slow.  A small
            # presentation-only poll lets real microphone RMS reach the orb in
            # time to feel continuous without rebuilding any page content.
            self._audio_timer = QTimer(self)
            self._audio_timer.setInterval(66)
            self._audio_timer.timeout.connect(self._refresh_orb_audio)
            self._sync_audio_timer()
            self._setup_tray()
            import os
            if os.getenv('ASHER_START_IN_COMMAND_CENTER', '0') == '1':
                QTimer.singleShot(150, lambda: self._set_companion_mode(True, manual=True))
            if os.getenv('ASHER_START_LISTENING', '0') == '1':
                QTimer.singleShot(250, self.toggle_listening)

        def select_page(self, name: str) -> None:
            # Keep legacy 'Conversation' as the timeline route. The primary
            # Conversation sidebar button targets Home, the voice/chat view.
            if name == 'Activity':
                name = 'Activity log'
            if name in {'Diagnostics', 'Safety'}:
                self.settings_page.select_section(name)
                name = 'Settings'
            page = self._pages.get(name)
            if page is None:
                return
            self.stack.setCurrentWidget(page)
            from asher.ui.web_chat_widget import sync
            sync(self.home)
            for button, (item, _icon) in zip(self._nav_buttons, NAV_ITEMS):
                primary = 'Conversation' if name in {'Home', 'Conversation'} else 'Activity' if name == 'Activity log' else 'Settings' if name in {'Settings','Confirmation','Permissions','Users & VoiceGuard'} else name
                button.setChecked(item == primary)
            if hasattr(self.home, "companion_host"):
                if page is self.home:
                    self.home.companion_host.resume_rendering()
                else:
                    self.home.companion_host.pause_rendering()
            self._refresh_views()

        def _run(
            self,
            function: Callable[..., Any],
            *args: Any,
            on_result: Callable[[Any], None] | None = None,
            on_finished: Callable[[], None] | None = None,
            on_error: Callable[[str], None] | None = None,
            **kwargs: Any,
        ) -> None:
            is_submit = function == self.controller.submit_text
            if is_submit and self._submit_busy:
                return
            epoch = self._request_epoch
            if is_submit:
                self._submit_busy = True
            def invoke():
                if is_submit and epoch != self._request_epoch:
                    raise CancelledError("Cancelled by user")
                return function(*args, **kwargs)
            worker = FunctionWorker(invoke)
            if is_submit:
                worker.signals.finished.connect(lambda: self._submit_settled(epoch))
            self._workers.add(worker)
            if on_result is not None:
                worker.signals.result.connect(lambda result: on_result(result) if not is_submit or epoch == self._request_epoch else None)
            if on_finished is not None:
                worker.signals.finished.connect(on_finished)
            if on_error is not None:
                worker.signals.error.connect(lambda error: on_error(error) if not is_submit or epoch == self._request_epoch else None)
            worker.signals.error.connect(lambda error: self._show_error(error) if not is_submit or epoch == self._request_epoch else None)
            worker.signals.finished.connect(lambda worker=worker: self._workers.discard(worker))
            QThreadPool.globalInstance().start(worker)

        def _show_error(self, message: str) -> None:
            self.header_message.setText(message)
            self.companion_mode.orb.set_state(AssistantState.ERROR)
            self.companion_mode.orb.set_overlay_text('ERROR', message)
            if getattr(self.home, "web_chat", None) is not None:
                self.home.web_chat.report_error(message)
            self.header_message.setVisible(True)
            self.header_state.setText("ERROR")
            self.header_state.setStyleSheet("color: #ffb4b4;")
            self._set_header_state_tone(AssistantState.ERROR, emergency_stopped=True)

        def _refresh_views(self) -> None:
            try:
                self.conversation_page.refresh(self.controller.conversation(), self.controller.live_steps())
                self._refresh_pending_views()
                self.memory_page.refresh(self.controller.list_memories())
                self.users_page.refresh(self.controller.list_users())
                self.permissions_page.refresh(self.controller.list_permissions())
                records = self.controller.audit_records()
                self.activity_page.refresh(records, self.controller.conversation(), self.controller.live_steps())
                self.confirmation_page.refresh_history(records)
                settings = self.controller.settings()
                self.settings_page.load(settings)
                self.home.refresh_settings(settings)
                self.companion_mode.refresh_settings(settings)
            except Exception as error:
                self._show_error(f"View refresh failed: {error}")
            if hasattr(self, "_accessibility"):
                self._accessibility.refresh()
            self._refresh_status()

        def submit_text(self) -> None:
            text = self.home.input.text().strip()
            if not text:
                return
            self.submit_text_from(text)

        def submit_text_from(self, text: str) -> None:
            text = str(text).strip()
            if text and not self.controller.status().emergency_stopped:
                def result(turn):
                    self._text_result(turn)
                    turns = self.controller.conversation()
                    related = [item for item in turns if item.request_id == getattr(turn, "request_id", "")]
                    failed = next((item for item in related if getattr(item, "error_code", "")), None)
                    if failed:
                        if not self.home.input.text().strip():
                            self.home.input.setText(text)
                        from asher.ui.recovery import recovery_actions
                        self.home.show_recovery_actions(recovery_actions(failed.error_code, failed.message))
                    elif self.home.input.text().strip() == text:
                        self.home.input.clear()
                def error(message):
                    if not self.home.input.text().strip():
                        self.home.input.setText(text)
                    from asher.ui.recovery import recovery_actions
                    self.home.show_recovery_actions(recovery_actions("", message))
                self._run(self.controller.submit_text, text, on_result=result, on_error=error)

        def _text_result(self, turn: ConversationTurn) -> None:
            identity = getattr(turn, "request_id", "")
            latest = getattr(self.controller.status(), "request_id", "")
            if identity and latest and identity != latest:
                return
            self.home.show_reply(turn.message)
            self._refresh_views()

        def _submit_settled(self, epoch):
            if epoch == self._request_epoch:
                self._submit_busy = False

        def _handle_esc_key(self):
            if self.mode_stack.currentWidget() is self.companion_mode:
                if self.isFullScreen():
                    self._leave_companion_fullscreen()
                else:
                    self._set_companion_mode(False)
            else:
                self.stop_current_task()

        def pause_current_task(self):
            controller = getattr(self, "controller", None)
            if controller is not None and hasattr(controller, "pause_task") and callable(controller.pause_task):
                self._run(controller.pause_task, on_result=lambda _result: self._refresh_views())
                return
            self._show_error('No pausable task is available in this controller.')
            return None

        def stop_current_task(self):
            self._request_epoch += 1
            self._submit_busy = False
            self.controller.stop_current_task()
            host = getattr(self.home, 'web_chat', None)
            if host is not None:
                host.busy = False
                host.error = ''
            self._leave_companion_fullscreen()
            self.header_message.setText("Cancelled by user")
            self._refresh_pending_views()
            self.conversation_page.refresh(self.controller.conversation(), self.controller.live_steps())
            self.activity_page.refresh(self.controller.audit_records(), self.controller.conversation(), self.controller.live_steps())
            if host is not None:
                host.publish(force=True)

        def start_push_to_talk(self):
            self._request_epoch += 1
            self._submit_busy = False
            host = getattr(self.home, "web_chat", None)
            if host is not None:
                host.busy = False
                host.error = ""
            try:
                self.controller.start_push_to_talk()
            except Exception as error:
                self._show_error(str(error))

        def end_push_to_talk(self):
            self.controller.end_push_to_talk()

        def toggle_listening(self) -> None:
            self._run(self.controller.toggle_listening, on_result=lambda _result: self._refresh_views())

        def set_voice_mode(self, mode: str) -> None:
            if mode not in {"hands_free", "push_to_talk"}:
                return
            if mode != self._voice_mode and self._voice_mode == "hands_free":
                try:
                    if self.controller.status().microphone_active:
                        self._run(self.controller.toggle_listening, on_result=lambda _result: self._refresh_views())
                except Exception:
                    pass
            self._voice_mode = mode
            page = getattr(self, "home", None)
            sync_mode = getattr(page, "sync_voice_mode", None)
            if callable(sync_mode):
                sync_mode(mode)

        def activate_voice_action(self) -> None:
            if self._voice_mode == "hands_free":
                self.toggle_listening()

        def begin_voice_action(self) -> None:
            if self._voice_mode == "push_to_talk":
                self.start_push_to_talk()

        def end_voice_action(self) -> None:
            if self._voice_mode == "push_to_talk":
                self.end_push_to_talk()

        def _handle_global_ptt_key(self, widget: QWidget, event: Any) -> bool:
            """Space is PTT outside editable text, without stealing text-entry Space."""
            if self._voice_mode != "push_to_talk" or isinstance(widget, (QLineEdit,)):
                return False
            ancestor = widget
            while ancestor is not None and ancestor is not self:
                if "WebEngine" in type(ancestor).__name__:
                    return False
                ancestor = ancestor.parentWidget()
            from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QPlainTextEdit, QTextEdit
            if isinstance(widget, (QAbstractSpinBox, QComboBox, QPlainTextEdit, QTextEdit)):
                return False
            if event.isAutoRepeat():
                return True
            if event.type() == QEvent.Type.KeyPress:
                if not self._ptt_key_held:
                    self._ptt_key_held = True
                    self.start_push_to_talk()
            elif event.type() == QEvent.Type.KeyRelease:
                if self._ptt_key_held:
                    self._ptt_key_held = False
                    self.end_push_to_talk()
            else:
                return False
            return True

        def refresh_task_stop(self, status: Any) -> None:
            active_states = {AssistantState.LISTENING, AssistantState.TRANSCRIBING,
                             AssistantState.THINKING, AssistantState.EXECUTING,
                             AssistantState.OBSERVING, AssistantState.SPEAKING,
                             AssistantState.AUTHENTICATING, AssistantState.WAKE_DETECTED}
            active = bool(status.busy or status.microphone_active or status.state in active_states)
            for button in (getattr(getattr(self, "home", None), "stop_button", None),):
                if button is None:
                    continue
                button.setObjectName("taskStopActive" if active else "taskStopIdle")
                button.setAccessibleName("Stop active request" if active else "Stop (no active request)")
                button.setToolTip("Cancel listening, execution, or speech" if active else "No active request")
                button.style().unpolish(button)
                button.style().polish(button)

        def approve_pending(self) -> None:
            self._run(self.controller.approve_pending, on_result=lambda _result: self._refresh_views())

        def reject_pending(self) -> None:
            self._run(self.controller.reject_pending, on_result=lambda _result: self._refresh_views())

        def reauthenticate_owner(self) -> None:
            self._run(
                self.controller.reauthenticate_owner,
                on_result=self._reauthentication_result,
            )

        def _reauthentication_result(self, _status: Any) -> None:
            self.header_message.setText(
                "Owner session re-authenticated with device credentials."
            )
            self._refresh_views()

        def emergency_stop(self) -> None:
            self._request_epoch += 1
            self._submit_busy = False
            self._run(self.controller.emergency_stop, on_result=lambda _result: self._refresh_views())

        def reset_emergency_stop(self) -> None:
            self._run(self.controller.reset_emergency_stop, on_result=lambda _result: self._refresh_views())

        def _setup_tray(self) -> None:
            self.tray = None
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            self.tray = QSystemTrayIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon), self)
            self.tray.setToolTip('ASHER - Private Windows voice assistant')
            menu = QMenu(self)
            for title, callback in [('Open ASHER', self._show_from_tray), ('Emergency stop', self.emergency_stop), ('Quit', self.close)]:
                action = QAction(title, menu)
                action.triggered.connect(callback)
                menu.addAction(action)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda reason: self._show_from_tray() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
            self.tray.show()

        def _show_from_tray(self) -> None:
            if self.isMinimized():
                self.showNormal()
            else:
                self.show()
            self.raise_()
            self.activateWindow()

        def _sync_renderers(self):
            active = self.isVisible() and not self.isMinimized()
            for renderer in (self.home.companion_host, self.home.studio_orb, self.companion_mode.orb):
                renderer.set_window_active(active)

        def changeEvent(self, event):
            super().changeEvent(event)
            if event.type() == QEvent.Type.WindowStateChange and hasattr(self, 'home'):
                self._sync_renderers()

        def showEvent(self, event):
            super().showEvent(event)
            if hasattr(self, 'home'):
                QTimer.singleShot(0, self._sync_renderers)

        def hideEvent(self, event):
            super().hideEvent(event)
            if hasattr(self, 'home'):
                self._sync_renderers()

        def closeEvent(self, event: Any) -> None:  # noqa: N802 - Qt callback name
            self._accessibility.detach()
            if self.tray is not None:
                self.tray.hide()
            self._timer.stop()
            self._audio_timer.stop()
            self._playback_timer.stop()
            self.home.companion_host.shutdown()
            self.home.studio_orb.shutdown()
            if self.home.web_chat is not None:
                self.home.web_chat.shutdown()
            self.companion_mode.orb.shutdown()
            if self._state_unsubscribe is not None:
                self._state_unsubscribe()
                self._state_unsubscribe = None
            close = getattr(self.controller, "close", None)
            if callable(close):
                close()
            # Give short controller jobs a chance to publish their final state;
            # no long-running provider is owned by the widget itself.
            QThreadPool.globalInstance().waitForDone(250)
            super().closeEvent(event)


AsherWindow = AsherMainWindow
__all__ = ["AsherMainWindow", "AsherWindow", "QT_AVAILABLE", "should_use_companion_mode"]
