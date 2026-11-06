"""Local web presentation for the existing desktop controller.

No HTTP server, remote script, raw shell endpoint or additional tool executor.
The bridge exposes only the same user operations as the native desktop buttons.
"""
from __future__ import annotations
import json
import os
import math
import inspect
from asher.core.cancellation import CancelledError
from asher.core.requests import current_request_id
from .privacy import privacy_snapshot, route_label
from .theme_tokens import PALETTE, web_tokens
from .recovery import recovery_actions
from pathlib import Path

# QtWebEngine can return transparent/blank captures on machines without a
# working GPU context (including Qt's offscreen test platform). Set Chromium's
# software-compatible path before constructing any WebEngine page.
_software_webengine = (
    os.getenv("QT_QPA_PLATFORM", "").casefold() == "offscreen"
    or os.getenv("ASHER_WEBENGINE_SOFTWARE_RENDERING", "").casefold() in {"1", "true", "yes"}
)
if _software_webengine:
    _flags = os.getenv("QTWEBENGINE_CHROMIUM_FLAGS", "").split()
    for _flag in ("--disable-gpu", "--disable-gpu-compositing", "--disable-features=VizDisplayCompositor",
                  "--use-gl=angle", "--use-angle=swiftshader"):
        if _flag not in _flags:
            _flags.append(_flag)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(_flags)
    os.environ.setdefault("QT_OPENGL", "software")

from .web_orb_widget import WEBENGINE_AVAILABLE

ROOT = Path(__file__).resolve().with_name('web_chat')
INDEX = ROOT / 'index.html'
PAGES = frozenset({'Home', 'Conversation', 'Companion', 'Memory', 'Activity log',
                   'Confirmation', 'Settings', 'Diagnostics', 'Safety', 'Activity', 'Permissions', 'Users & VoiceGuard'})


def local_asset_allowed(url) -> bool:
    if url.scheme() == 'qrc':
        return url.path() == '/qtwebchannel/qwebchannel.js'
    if not url.isLocalFile():
        return False
    try:
        Path(url.toLocalFile()).resolve().relative_to(ROOT)
        return True
    except (ValueError, OSError):
        return False


if WEBENGINE_AVAILABLE:
    from PySide6.QtCore import QObject, QThreadPool, QTimer, QUrl, Signal, Slot, Qt
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
    from PySide6.QtWebChannel import QWebChannel
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from .workers import FunctionWorker
    from .conversation_home import tool_outcome_label

    class AssetInterceptor(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):
            info.block(not local_asset_allowed(info.requestUrl()))

    class LocalPage(QWebEnginePage):
        def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
            return bool(is_main_frame and url.isLocalFile() and Path(url.toLocalFile()).resolve() == INDEX)

        def createWindow(self, window_type):
            return None

    class ChatBridge(QObject):
        snapshot = Signal(str)
        tokens = Signal(str, str)

        def __init__(self, host):
            super().__init__(host)
            self.host = host

        @Slot()
        def ready(self):
            self.host.connected = True
            self.host.readyChanged.emit(True)
            self.host.publish(force=True)

        @Slot(str, result=bool)
        def sendMessage(self, text):
            return self.host.submit(text)

        @Slot()
        def toggleVoice(self):
            try:
                if not self.host.window.controller.status().emergency_stopped:
                    self.host.window.toggle_listening()
            except Exception as error:
                self.host.report_error(str(error))

        @Slot()
        def stop(self):
            self.host.window.emergency_stop()

        @Slot()
        def stopCurrentTask(self):
            self.host.window.stop_current_task()

        @Slot(str, str)
        def recover(self, action, payload):
            self.host.window.perform_recovery(action, payload)

        @Slot(str, str)
        def memoryAction(self, action, memory_id):
            self.host.window.open_referenced_memory(action, memory_id)

        @Slot()
        def startPushToTalk(self):
            self.host.window.start_push_to_talk()

        @Slot()
        def endPushToTalk(self):
            self.host.window.end_push_to_talk()

        @Slot()
        def resetStop(self):
            self.host.window.reset_emergency_stop()

        @Slot()
        def verifySession(self):
            self.host.window.reauthenticate_owner()

        @Slot(str)
        def navigate(self, name):
            if name not in PAGES:
                return
            if name == 'Companion':
                self.host.window.home.set_companion_view(True)
            else:
                self.host.window.select_page(name)

    class WebChatHost(QWidget):
        readyChanged = Signal(bool)

        def __init__(self, window, parent=None):
            super().__init__(parent)
            self.window = window
            self.connected = False
            self.busy = False
            self.error = ''
            self._closed = False
            self._signature = None
            self.bridge = ChatBridge(self)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            self.view = QWebEngineView(self)
            self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            layout.addWidget(self.view)
            self.profile = QWebEngineProfile(self)
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
            self.interceptor = AssetInterceptor(self.profile)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.page = LocalPage(self.profile, self.view)
            self.page.setBackgroundColor(QColor(PALETTE['canvas']))
            self.view.setPage(self.page)
            settings = self.page.settings()
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
            self.channel = QWebChannel(self.page)
            self.channel.registerObject('asher', self.bridge)
            self.page.setWebChannel(self.channel)
            self.page.renderProcessTerminated.connect(lambda *_: self.fail())
            self.view.loadFinished.connect(lambda ok: None if ok else self.fail())
            if hasattr(self.page, 'permissionRequested'):
                self.page.permissionRequested.connect(lambda permission: permission.deny())
            self.view.load(QUrl.fromLocalFile(str(INDEX)))
            self._ready_timer = QTimer(self)
            self._ready_timer.setSingleShot(True)
            self._ready_timer.timeout.connect(self._check_ready)
            self._ready_timer.start(10000)

        def _check_ready(self):
            if not self.connected and not self._closed:
                self.fail()

        def fail(self):
            if self._closed:
                return
            self.connected = False
            self.readyChanged.emit(False)

        def report_error(self, message):
            self.error = str(message)[:1000]
            self.publish(force=True)

        def submit(self, text):
            text = str(text).strip()
            if self._closed or not self.connected or self.busy or not text or len(text) > 12000:
                return False
            try:
                if self.window.controller.status().emergency_stopped:
                    return False
            except Exception as error:
                self.report_error(error)
                return False
            self.busy = True
            self.error = ''
            epoch = getattr(self.window, "_request_epoch", 0)
            def emit_token(chunk):
                if epoch == getattr(self.window, "_request_epoch", 0):
                    request_id = current_request_id()
                    if request_id:
                        self.bridge.tokens.emit(request_id, str(chunk))
            def invoke():
                if epoch != getattr(self.window, "_request_epoch", 0):
                    raise CancelledError("Cancelled by user")
                submit_text = self.window.controller.submit_text
                try:
                    supports_tokens = "on_token" in inspect.signature(submit_text).parameters
                except (TypeError, ValueError):
                    supports_tokens = False
                return submit_text(text, on_token=emit_token) if supports_tokens else submit_text(text)
            worker = FunctionWorker(invoke)
            worker.request_epoch = epoch
            self.window._workers.add(worker)
            worker.signals.result.connect(lambda result: self.window._text_result(result) if epoch == getattr(self.window, "_request_epoch", 0) else None)
            worker.signals.error.connect(lambda error: self.report_error(error) if epoch == getattr(self.window, "_request_epoch", 0) else None)
            worker.signals.finished.connect(lambda: self._settled(worker))
            QThreadPool.globalInstance().start(worker)
            self.publish(force=True)
            return True

        def _settled(self, worker):
            self.window._workers.discard(worker)
            if getattr(worker, "request_epoch", 0) == getattr(self.window, "_request_epoch", 0):
                self.busy = False
            self.publish(force=True)

        def publish(self, status=None, force=False):
            if self._closed or not self.connected:
                return
            try:
                status = status or self.window.controller.status()
                level = float(getattr(status, 'microphone_level', 0.0)) if status.microphone_active and not status.emergency_stopped else 0.0
                level = max(0.0, min(1.0, level)) if math.isfinite(level) else 0.0
                data = {
                    'privacy': privacy_snapshot(status), 'designTokens': web_tokens(), 'microphoneLevel': level,
                    'recovery': [item.to_dict() for item in recovery_actions('', status.message)],
                    'state': status.state.value, 'message': status.message,
                    'requestId': getattr(status, 'request_id', ''),
                    'stopped': bool(status.emergency_stopped), 'microphone': bool(status.microphone_active),
                    'offline': bool(status.offline), 'apiConfigured': bool(status.api_configured),
                    'reasoningMode': getattr(status, 'reasoning_mode', 'offline_only'),
                    'sessionActive': bool(status.owner_session_active), 'busy': self.busy or getattr(status, 'busy', False), 'error': self.error,
                    'pending': self.window.controller.pending_action() is not None,
                    'turns': [{'sender': t.sender, 'message': t.message, 'kind': getattr(t, 'kind', 'conversation'), 'reasoningRoute': route_label(getattr(t, 'reasoning_route', None)), 'toolName': getattr(t, 'tool_name', ''), 'status': getattr(t, 'status', ''), 'outcome': tool_outcome_label(t) if getattr(t, 'kind', '') == 'tool' else '', 'requestId': getattr(t, 'request_id', ''), 'errorCode': getattr(t, 'error_code', ''), 'errorTarget': getattr(t, 'error_target', ''), 'memoryRefs': getattr(t, 'memory_refs', ()), 'recoveryActions': [item.to_dict() for item in recovery_actions(getattr(t, 'error_code', ''), t.message)]} for t in self.window.controller.conversation()[-100:]],
                }
                raw = json.dumps(data, ensure_ascii=False)
            except Exception:
                # A failed status fetch must not leave a previously enabled input usable.
                raw = json.dumps({'state':'error','message':'Assistant status unavailable','stopped':True,
                                  'microphone':False,'offline':True,'sessionActive':False,'busy':False,
                                  'error':'Assistant status unavailable. Open Diagnostics.','pending':False,'turns':[]})
            if force or raw != self._signature:
                self._signature = raw
                self.bridge.snapshot.emit(raw)

        def showEvent(self, event):
            super().showEvent(event)
            QTimer.singleShot(0, self._sync_viewport)

        def _sync_viewport(self):
            if self._closed or not self.isVisible():
                return
            self.view.resize(max(1, self.width()-1), self.height())
            self.layout().invalidate()
            self.layout().activate()
            self.view.resize(self.size())

        def shutdown(self):
            if self._closed:
                return
            self._closed = True
            self.connected = False
            self._ready_timer.stop()
            self.channel.deregisterObject(self.bridge)
            self.page.setWebChannel(None)
            self.view.stop()
            self.view.close()
            # A profile must outlive its pages, including deferred deletion.
            # Closing the window can release this host before that event runs.
            self.profile.setParent(QApplication.instance())
            self.page.destroyed.connect(self.profile.deleteLater)
            self.page.deleteLater()
            self.view.deleteLater()


def install(home):
    """Keep the native UI as a fallback and as the existing companion workspace."""
    home.web_chat = None
    if not WEBENGINE_AVAILABLE or os.getenv('ASHER_WEB_UI', '1') == '0' or not INDEX.is_file():
        return
    root = home.layout()
    panel = QWidget(home)
    legacy = QVBoxLayout(panel)
    legacy.setContentsMargins(0, 0, 0, 0)
    legacy.setSpacing(0)
    while root.count():
        item = root.takeAt(0)
        if item.widget():
            legacy.addWidget(item.widget(), item.stretch() if hasattr(item, 'stretch') else 0)
        elif item.layout():
            legacy.addLayout(item.layout())
    home._native_panel = panel
    root.addWidget(panel)
    home.web_chat = WebChatHost(home.window, home)
    root.addWidget(home.web_chat, 1)
    home.web_chat.hide()
    home.web_chat.readyChanged.connect(lambda _: sync(home))


def sync(home):
    host = getattr(home, 'web_chat', None)
    if host is None:
        return
    web = host.connected and not home._companion_view
    home._native_panel.setVisible(not web)
    host.setVisible(web)
    window = home.window
    if not hasattr(window, 'stack'):
        return
    active = web and window.stack.currentWidget() is home
    window.sidebar.setVisible(not active)
    window.header.setVisible(not active)
    window.workspace_shell_layout.setContentsMargins(0, 0, 0, 0) if active else window.workspace_shell_layout.setContentsMargins(0, 0, 16, 16)
    window.workspace_shell_layout.setSpacing(0 if active else 10)
    if active:
        home.companion_host.pause_rendering()
