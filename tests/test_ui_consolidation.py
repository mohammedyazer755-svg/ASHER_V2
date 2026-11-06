"""Workflow regressions for consolidated navigation and controller-backed views."""
import os
import unittest
from datetime import timedelta
from unittest.mock import patch

from asher.ui import is_available
from asher.ui.controller import AuditRecord, ConversationTurn, LiveStep, PendingAction
from asher.types import RiskLevel, utc_now


@unittest.skipUnless(is_available(), 'PySide6 is optional')
class ConsolidatedUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        self.environment = patch.dict(os.environ, {'ASHER_WEB_UI': '0'})
        self.environment.start()
        self.controller = _controller()
        self.window = AsherMainWindow(self.controller)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self.environment.stop()

    def test_primary_navigation_routes_to_home_activity_and_memory(self):
        buttons = self.window._nav_buttons
        self.assertEqual([b.toolTip() for b in buttons], ['Conversation', 'Tasks', 'Activity', 'Memory', 'Settings'])
        for button, target in zip(buttons, [self.window.home, self.window.tasks_page, self.window.activity_page, self.window.memory_page, self.window.settings_page]):
            button.click()
            self.assertIs(self.window.stack.currentWidget(), target)
            self.assertTrue(button.isChecked())
        self.window.select_page('Conversation')
        self.assertIs(self.window.stack.currentWidget(), self.window.conversation_page)

    def test_sidebar_collapse_is_user_selected_and_persisted(self):
        self.assertEqual(self.window.sidebar.width(), 190)
        self.window.set_sidebar_collapsed(True)
        self.app.processEvents()
        self.assertEqual(self.window.sidebar.width(), 78)
        self.assertTrue(self.controller.ui_preference('sidebar_collapsed'))
        self.window.set_sidebar_collapsed(False)
        self.app.processEvents()
        self.assertEqual(self.window.sidebar.width(), 190)
        self.assertFalse(self.controller.ui_preference('sidebar_collapsed'))

    def test_voice_mode_selector_has_one_mic_action_and_clean_names(self):
        page = self.window.home
        self.assertIs(page.ptt_button, page.listen_button)
        self.assertEqual(page.chat_hands_free_mode.accessibleName(), 'Hands-free wake word mode')
        self.assertEqual(page.chat_ptt_mode.accessibleName(), 'Push-to-Talk hold Space mode')
        self.assertEqual(page.listen_button.accessibleName(), 'Talk to Asher')
        page.chat_ptt_mode.click()
        self.assertEqual(self.window._voice_mode, 'push_to_talk')
        self.assertTrue(page.dashboard_ptt_mode.isChecked())
        page.dashboard_hands_free_mode.click()
        self.assertEqual(self.window._voice_mode, 'hands_free')
        self.assertTrue(page.chat_hands_free_mode.isChecked())

    def test_task_stop_uses_high_contrast_only_while_assistant_is_active(self):
        from types import SimpleNamespace
        from asher.core.state import AssistantState
        idle = SimpleNamespace(state=AssistantState.STANDBY, busy=False, microphone_active=False)
        active = SimpleNamespace(state=AssistantState.THINKING, busy=True, microphone_active=False)
        self.window.refresh_task_stop(idle)
        self.assertEqual(self.window.home.stop_button.objectName(), 'taskStopIdle')
        self.window.refresh_task_stop(active)
        self.assertEqual(self.window.home.stop_button.objectName(), 'taskStopActive')
        self.assertEqual(self.window.home.stop_button.accessibleName(), 'Stop active request')

    def test_hold_space_uses_ptt_outside_editors_and_never_steals_typed_space(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from unittest.mock import patch
        self.window.set_voice_mode('push_to_talk')
        target = self.window._nav_buttons[0]
        target.setFocus()
        self.app.processEvents()
        with patch.object(self.window, 'start_push_to_talk') as start, patch.object(self.window, 'end_push_to_talk') as end:
            QTest.keyPress(target, Qt.Key.Key_Space)
            QTest.keyRelease(target, Qt.Key.Key_Space)
            start.assert_called_once()
            end.assert_called_once()
        self.window.home.input.setFocus()
        with patch.object(self.window, 'start_push_to_talk') as start:
            QTest.keyClick(self.window.home.input, Qt.Key.Key_Space)
            start.assert_not_called()

    def test_settings_sections_and_draft_survive_navigation(self):
        page = self.window.settings_page
        self.assertEqual([page.tabs.tabText(i) for i in range(page.tabs.count())],
                         ['Voice', 'Models', 'Privacy', 'Appearance', 'Advanced', 'Diagnostics', 'Safety'])
        page.speed.setValue(1.4)
        self.window.select_page('Memory')
        self.window.select_page('Settings')
        self.assertEqual(page.speed.value(), 1.4)
        self.window.select_page('Diagnostics')
        self.assertIs(self.window.stack.currentWidget(), page)
        self.assertIs(page.tabs.currentWidget(), page.diagnostics)
        self.window.select_page('Safety')
        self.assertIs(page.tabs.currentWidget(), page.sections['Safety'])

    def test_restore_defaults_stages_changes_without_mutating_controller(self):
        page = self.window.settings_page
        original = self.controller.settings()
        page.speed.setValue(1.8)
        with patch.object(self.controller, 'update_settings') as update:
            page.restore.click()
            update.assert_not_called()
        self.assertEqual(page.speed.value(), 1.0)
        self.assertTrue(page.offline.isChecked())
        self.assertFalse(page.api.isChecked())
        self.assertEqual(self.controller.settings(), original)
        with patch.object(self.window, '_run') as dispatch:
            page.save.click()
        self.assertEqual(dispatch.call_args.kwargs['speech_speed'], 1.0)

    def test_memory_search_hides_sensitive_values_until_revealed(self):
        self.controller.create_memory('Editor', 'VS Code')
        self.controller.create_memory('Personal note', 'hidden phrase', sensitivity='sensitive', consented=True)
        self.window._refresh_views()
        page = self.window.memory_page
        page.search.setText('hidden phrase')
        self.assertEqual(page.table.rowCount(), 0)
        page.reveal_sensitive.setChecked(True)
        self.assertEqual(page.table.rowCount(), 1)
        page.search.setText('editor')
        self.assertEqual(page.table.rowCount(), 1)
        page.table.selectRow(0)
        selected = page.selected_id()
        page.refresh(self.controller.list_memories())
        self.assertEqual(page.selected_id(), selected)

    def test_wipe_requires_confirmation_and_deletes_only_confirmed_snapshot(self):
        from PySide6.QtWidgets import QMessageBox
        self.controller.create_memory('First', 'one')
        self.controller.create_memory('Second', 'two')
        self.window._refresh_views()
        with patch('asher.ui.views.memory_view.QMessageBox.question', return_value=QMessageBox.StandardButton.No), patch.object(self.window, '_run') as dispatch:
            self.window.wipe_memories()
            dispatch.assert_not_called()
        with patch('asher.ui.views.memory_view.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(self.window, '_run') as dispatch:
            self.window.wipe_memories()
        self.assertFalse(self.window.memory_page.wipe_button.isEnabled())
        self.controller.create_memory('Added after confirmation', 'three')
        dispatch.call_args.args[0]()
        dispatch.call_args.kwargs['on_finished']()
        self.assertEqual([r.key for r in self.controller.list_memories()], ['Added after confirmation'])
        self.assertTrue(self.window.memory_page.wipe_button.isEnabled())

    def test_activity_combines_ordered_evidence_and_escaped_execution_steps(self):
        now = utc_now()
        turn = ConversationTurn('You', '<b>literal message</b>', now)
        record = AuditRecord(now - timedelta(seconds=1), 'apps.launch', 'complete', {'app': 'Calculator'})
        step = LiveStep('step-1', 'Open <Calculator>', 'executing', '<script>literal</script>')
        self.window.activity_page.refresh((record,), (turn,), (step,))
        text = self.window.activity_page.timeline.toPlainText()
        self.assertLess(text.index('apps.launch'), text.index('literal message'))
        self.assertIn('<b>literal message</b>', text)
        self.assertIn('Open <Calculator>', text)
        self.assertIn('<script>literal</script>', text)

    def test_quick_submit_keeps_home_editor_intact_and_uses_controller(self):
        page = self.window.conversation_page
        self.window.home.input.setText('unsent home draft')
        page.quick_input.setText('Open calculator')
        with patch.object(self.window, '_run') as dispatch:
            page.quick_input.returnPressed.emit()
        self.assertEqual(dispatch.call_args.args, (self.controller.submit_text, 'Open calculator'))
        self.assertEqual(self.window.home.input.text(), 'unsent home draft')
        self.assertEqual(page.quick_input.text(), '')

    def test_approval_history_comes_from_controller_audit(self):
        self.controller.stage_confirmation(PendingAction('approval-1', 'delete', 'example', 'remove example', {}, RiskLevel.SENSITIVE))
        self.window._refresh_views()
        self.assertTrue(self.window.confirmation_page.approve.isEnabled())
        self.controller.reject_pending()
        self.window._refresh_views()
        page = self.window.confirmation_page
        self.assertFalse(page.approve.isEnabled())
        results = [page.history.item(row, 2).text() for row in range(page.history.rowCount())]
        self.assertIn('pending', results)
        self.assertIn('rejected', results)

    def test_denied_wipe_keeps_memories_and_reenables_control(self):
        from PySide6.QtWidgets import QMessageBox
        self.controller.create_memory('Private', 'retained')
        self.window._refresh_views()
        with patch('asher.ui.views.memory_view.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(self.controller, 'delete_memory', side_effect=PermissionError('Owner session required')), patch('asher.ui.window.QThreadPool') as pool:
            pool.globalInstance().start.side_effect = lambda worker: worker.run()
            self.window.wipe_memories()
        self.assertEqual(len(self.controller.list_memories()), 1)
        self.assertTrue(self.window.memory_page.wipe_button.isEnabled())
        self.assertIn('Owner session required', self.window.header_message.text())
