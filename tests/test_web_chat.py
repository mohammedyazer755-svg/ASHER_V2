"""Web controller boundary: the web surface cannot expand action authority."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from asher.ui.web_chat_widget import WEBENGINE_AVAILABLE, ROOT, PAGES

if WEBENGINE_AVAILABLE:
    from PySide6.QtCore import QObject, QUrl
    from asher.ui.web_chat_widget import ChatBridge, WebChatHost, local_asset_allowed


@unittest.skipUnless(WEBENGINE_AVAILABLE, 'QtWebEngine is optional')
class WebChatBoundaryTests(unittest.TestCase):
    def host(self, stopped=False):
        class Host(QObject):
            submit = WebChatHost.submit
            _settled = WebChatHost._settled
        host = Host()
        host._closed = False
        host.connected = True
        host.busy = False
        host.error = ''
        host.window = SimpleNamespace(controller=Mock(), _workers=set(),
                                      _text_result=Mock(), toggle_listening=Mock(),
                                      emergency_stop=Mock(), reset_emergency_stop=Mock(),
                                      reauthenticate_owner=Mock(), select_page=Mock(),
                                      home=SimpleNamespace(set_companion_view=Mock()))
        host.window.controller.status.return_value = SimpleNamespace(emergency_stopped=stopped)
        host.publish = Mock()
        host.report_error = Mock()
        return host

    def test_untrusted_web_assets_are_blocked(self):
        self.assertTrue(local_asset_allowed(QUrl.fromLocalFile(str(ROOT/'app.js'))))
        self.assertTrue(local_asset_allowed(QUrl('qrc:///qtwebchannel/qwebchannel.js')))
        for url in ['https://example.com/script.js', 'http://127.0.0.1:11434/api/chat',
                    'file:///etc/passwd', 'qrc:///other.js', 'data:text/html,hello']:
            self.assertFalse(local_asset_allowed(QUrl(url)), url)

    def test_stopped_or_unknown_status_never_submits(self):
        host = self.host(stopped=True)
        self.assertFalse(host.submit('Open calculator'))
        host.window.controller.submit_text.assert_not_called()
        host.window.controller.status.side_effect = RuntimeError('status unavailable')
        self.assertFalse(host.submit('Open calculator'))
        host.window.controller.submit_text.assert_not_called()

    def test_voice_is_blocked_but_emergency_controls_remain_reachable(self):
        host = self.host(stopped=True)
        bridge = ChatBridge(host)
        bridge.toggleVoice()
        host.window.toggle_listening.assert_not_called()
        bridge.stop()
        bridge.resetStop()
        host.window.emergency_stop.assert_called_once()
        host.window.reset_emergency_stop.assert_called_once()

    def test_submit_uses_existing_controller_and_prevents_duplicate_jobs(self):
        host = self.host()
        with patch('asher.ui.web_chat_widget.QThreadPool') as pool:
            self.assertTrue(host.submit('  Open calculator  '))
            self.assertTrue(host.busy)
            self.assertFalse(host.submit('Open calculator'))
            pool.globalInstance().start.assert_called_once()
            worker = pool.globalInstance().start.call_args.args[0]
            worker.run()
            host.window.controller.submit_text.assert_called_once_with('Open calculator')
            self.assertFalse(host.busy)
            self.assertFalse(host.window._workers)

    def test_navigation_is_an_allowlist_not_an_execution_endpoint(self):
        host = self.host()
        bridge = ChatBridge(host)
        bridge.navigate('powershell.exe')
        bridge.navigate('https://example.com')
        host.window.select_page.assert_not_called()
        bridge.navigate('Settings')
        host.window.select_page.assert_called_once_with('Settings')
        bridge.navigate('Companion')
        host.window.home.set_companion_view.assert_called_once_with(True)

    def test_oversized_empty_disconnected_and_closed_requests_are_rejected(self):
        host = self.host()
        for value in ['', '   ', 'x'*12001]:
            self.assertFalse(host.submit(value))
        host.connected = False
        self.assertFalse(host.submit('Open calculator'))
        host.connected = True
        host._closed = True
        self.assertFalse(host.submit('Open calculator'))
        host.window.controller.submit_text.assert_not_called()
