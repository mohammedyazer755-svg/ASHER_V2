"""Phase 4 regressions: presentation never grants security permissions."""
from __future__ import annotations

from dataclasses import replace
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from asher.core.state import AssistantState
from asher.ui.companion_state import orb_phase
from asher.ui.privacy import privacy_snapshot, LOCAL_BADGE, CLOUD_BADGE
from asher.ui.theme_tokens import PALETTE, contrast_ratio, css_variables

ROOT = Path(__file__).resolve().parents[1]


class Phase4Contracts(unittest.TestCase):
    def test_text_tokens_pass_on_all_dark_surfaces(self):
        for foreground in ('primary', 'secondary', 'accent', 'danger_text', 'positive', 'warning'):
            for background in ('canvas', 'surface', 'elevated'):
                with self.subTest(foreground=foreground, background=background):
                    self.assertGreaterEqual(contrast_ratio(PALETTE[foreground], PALETTE[background]), 4.5)
        self.assertGreaterEqual(contrast_ratio(PALETTE['canvas'], PALETTE['danger']), 4.5)
        self.assertGreaterEqual(contrast_ratio(PALETTE['canvas'], PALETTE['accent']), 4.5)
        self.assertAlmostEqual(contrast_ratio('#ffffff', '#000000'), 21.)

    def test_web_styles_keep_authoritative_tokens(self):
        css = (ROOT / 'asher/ui/web_chat/style.css').read_text(encoding='utf-8')
        self.assertIn(css_variables().strip(), css)
        self.assertIn(':focus-visible', css)
        self.assertIn('prefers-reduced-motion', css)

    def test_every_web_control_has_explicit_metadata(self):
        class Inventory(HTMLParser):
            controls = []
            def handle_starttag(self, tag, attrs):
                data = dict(attrs)
                if tag in {'button', 'input', 'textarea', 'select'} or data.get('role') == 'meter':
                    self.controls.append(data)
        parser = Inventory()
        parser.feed((ROOT / 'asher/ui/web_chat/index.html').read_text(encoding='utf-8'))
        self.assertGreater(len(parser.controls), 15)
        for attrs in parser.controls:
            with self.subTest(control=attrs.get('id', attrs)):
                self.assertTrue(attrs.get('aria-label'))
                self.assertTrue(attrs.get('aria-description'))

    def test_navigation_accessibility_names_are_clean_and_voice_mode_is_one_action(self):
        page = (ROOT / 'asher/ui/web_chat/index.html').read_text(encoding='utf-8')
        self.assertIn('aria-label="Conversation"', page)
        self.assertIn('aria-label="Settings"', page)
        self.assertNotIn('ConversationCtrl L', page)
        self.assertNotIn('Settings1', page)
        self.assertIn('id="mode-hands-free"', page)
        self.assertIn('id="mode-ptt"', page)
        self.assertEqual(page.count('id="voice"'), 1)
        self.assertNotIn('id="ptt"', page)
        self.assertIn('<h1>How can I help?</h1>', page)

    def test_cloud_badge_describes_configuration_even_while_offline(self):
        local = SimpleNamespace(api_configured=False, cloud_provider_configured=False)
        self.assertEqual(privacy_snapshot(local)['label'], LOCAL_BADGE)
        local.offline = True
        local.cloud_provider_configured = True
        self.assertEqual(privacy_snapshot(local)['label'], CLOUD_BADGE)
        self.assertTrue(privacy_snapshot(local)['cloudConfigured'])

    def test_orb_has_only_four_canonical_phases(self):
        for state in AssistantState:
            self.assertIn(orb_phase(state), {'idle', 'listening', 'thinking', 'speaking'})
        self.assertEqual(orb_phase(AssistantState.STANDBY), 'idle')
        self.assertEqual(orb_phase(AssistantState.LISTENING), 'listening')
        self.assertEqual(orb_phase(AssistantState.EXECUTING), 'thinking')
        self.assertEqual(orb_phase(AssistantState.SPEAKING), 'speaking')

    @unittest.skipUnless(shutil.which('node'), 'Node is optional for JavaScript execution')
    def test_actual_orb_wrapper_delegates_animation_owner_and_matches_native_states(self):
        source = (ROOT / 'asher/ui/web_orb/orb.js').read_text(encoding='utf-8')
        source = re.sub(r'^import .*?;\s*', '', source)
        expected = {s.value: orb_phase(s) for s in AssistantState}
        # The native fallback keeps its four-phase compatibility palette;
        # the live 3D renderer now distinguishes execution and blocked states.
        for state in ('executing', 'acting', 'observing', 'working'):
            if state in expected:
                expected[state] = 'working'
        for state in ('paused', 'stopped', 'cancelled', 'waiting_owner', 'awaiting_confirmation'):
            if state in expected:
                expected[state] = 'paused'
        expected['error'] = 'error'
        expected['locked'] = 'locked'
        script = """
import assert from 'node:assert/strict';
const frames=new Map(); let next=0;
globalThis.requestAnimationFrame=f=>{frames.set(++next,f);return next;};
globalThis.cancelAnimationFrame=id=>frames.delete(id);
const mock={active:false,motion:1,setActive(v){this.active=v;},setMotion(v){this.motion=v;},
 setAssistantPhase(v){this.phase=v;},setAudioLevel(v){this.audio=v;},diagnostics(){return {active:this.active};},
 zoomBy(){},rotateBy(){},setExpansion(){},getExpansion(){return 0;},
 zoomIn(){},zoomOut(){},resetView(){},dispose(){this.active=false;}};
const createOrbScene=()=>mock;
""" + source + """
const orb=createAsherOrbRenderer({style:{}});
assert.equal(frames.size,0);
orb.setActive(true); assert.equal(frames.size,0); assert.equal(mock.active,true);
orb.setDocumentVisible(false); assert.equal(frames.size,0); assert.equal(mock.active,false);
orb.setDocumentVisible(true); assert.equal(frames.size,0); assert.equal(mock.active,true);
orb.setActive(false); assert.equal(frames.size,0);
orb.setActive(true); orb.setReducedMotion(true); assert.equal(frames.size,0); assert.equal(mock.motion,0);
orb.setReducedMotion(false); assert.equal(frames.size,0); assert.equal(mock.motion,1);
orb.setAudioLevel(.75); assert.equal(mock.audio,.75);
orb.setAudioLevel(NaN); assert.equal(mock.audio,0);
""" + f"for(const [state,phase] of Object.entries({json.dumps(expected)})) {{ orb.setState(state); assert.equal(orb.snapshot().phase,phase); assert.equal(mock.phase,phase); }}\n" + """
orb.dispose(); assert.equal(frames.size,0);
orb.setActive(true); assert.equal(frames.size,0); assert.equal(mock.active,false);
"""
        result = subprocess.run([shutil.which('node'), '--input-type=module'], input=script,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


class Phase4AdapterTests(unittest.TestCase):
    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_minimal_setting_persists_without_exposing_provider_secrets(self):
        from asher.agent.controller import CompanionController
        from asher.config import AsherConfig
        from asher.ui.companion_adapter import CompanionDesktopController
        with tempfile.TemporaryDirectory() as directory:
            config = replace(AsherConfig.load(directory), ollama_local=False, ollama_url='http://remote.invalid:11434')
            adapter = CompanionDesktopController(CompanionController(config))
            try:
                self.assertTrue(adapter.status().cloud_provider_configured)
                snapshot = json.dumps(privacy_snapshot(adapter.status()))
                self.assertNotIn('remote.invalid', snapshot)
                adapter.update_settings(low_resource_mode=True)
                with self.assertRaises(ValueError):
                    adapter.update_settings(low_resource_mode='true')
            finally:
                adapter.close()
            adapter = CompanionDesktopController(CompanionController(config))
            try:
                self.assertTrue(adapter.settings().low_resource_mode)
            finally:
                adapter.close()


try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QLineEdit, QVBoxLayout, QHeaderView, QMessageBox
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


@unittest.skipUnless(QT_AVAILABLE, 'Qt is optional')
class Phase4QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(['phase4'])

    def test_keyboard_traversal_return_focus_ring_and_dynamic_editor(self):
        from asher.ui.accessibility import AccessibilityPolicy, FocusRing
        root = QWidget(); layout = QVBoxLayout(root)
        first = QPushButton('First'); second = QLineEdit(); second.setPlaceholderText('Second')
        layout.addWidget(first); layout.addWidget(second)
        policy = AccessibilityPolicy(root)
        try:
            root.show(); root.activateWindow(); first.setFocus(); self.app.processEvents()
            self.assertTrue(first.findChild(FocusRing).isVisible())
            clicks = []; first.clicked.connect(lambda: clicks.append(True))
            QTest.keyClick(first, Qt.Key.Key_Return); self.assertEqual(clicks, [True])
            QTest.keyClick(first, Qt.Key.Key_Tab); self.assertIs(self.app.focusWidget(), second)
            QTest.keyClick(second, Qt.Key.Key_Backtab); self.assertIs(self.app.focusWidget(), first)
            dynamic = QLineEdit(root); dynamic.setPlaceholderText('New value'); layout.addWidget(dynamic)
            dynamic.show(); self.app.processEvents()
            self.assertEqual(dynamic.accessibleName(), 'New value')
            self.assertTrue(dynamic.accessibleDescription())
        finally:
            policy.detach(); root.close()

    def test_keyboard_ptt_releases_on_focus_loss(self):
        from asher.ui.accessibility import AccessibilityPolicy
        root = QWidget(); layout = QVBoxLayout(root); button = QPushButton('Hold to talk')
        button.setProperty('pushToTalk', True); layout.addWidget(button)
        other = QLineEdit(); layout.addWidget(other); policy = AccessibilityPolicy(root)
        events = []; button.pressed.connect(lambda: events.append('press')); button.released.connect(lambda: events.append('release'))
        try:
            root.show(); root.activateWindow(); button.setFocus(); self.app.processEvents()
            QTest.keyPress(button, Qt.Key.Key_Space); self.assertEqual(events, ['press'])
            other.setFocus(); self.app.processEvents(); self.assertEqual(events, ['press', 'release'])
        finally:
            policy.detach(); root.close()

    def test_minimal_mode_skips_webgl_and_pauses_on_hide_or_minimize(self):
        from asher.ui.web_orb_widget import CompanionOrbHost
        host = CompanionOrbHost(); host.set_low_resource_mode(True)
        try:
            host.show(); host.set_state(AssistantState.THINKING); self.app.processEvents()
            self.assertIsNone(host._view)
            self.assertTrue(host._minimal._timer.isActive())
            self.assertFalse(host.bridge._active)
            self.assertFalse(host.set_gesture_enabled(True))
            host.set_window_active(False); self.assertFalse(host._minimal._timer.isActive())
            host.set_window_active(True); self.assertTrue(host._minimal._timer.isActive())
            host.showMinimized(); host.set_window_active(False); self.assertFalse(host._minimal._timer.isActive())
            host.showNormal(); host.set_window_active(True); self.app.processEvents()
            host.hide(); self.assertFalse(host._minimal._timer.isActive())
        finally:
            host.shutdown(); host.close()

    def test_memory_inline_edits_require_confirmation_and_keep_protected_values_locked(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        controller = _controller()
        public = controller.create_memory('Project', 'Before', 'goal', 'private')
        sensitive = controller.create_memory('Health note', 'Protected detail', 'semantic', 'sensitive', consented=True)
        window = AsherMainWindow(controller)
        try:
            page = window.memory_page
            def row_for(identity):
                return next(i for i in range(page.table.rowCount()) if page.table.verticalHeaderItem(i).data(Qt.ItemDataRole.UserRole) == identity)
            cell = page.table.item(row_for(sensitive.memory_id), 1)
            self.assertEqual(cell.text(), '[protected]')
            self.assertFalse(cell.flags() & Qt.ItemFlag.ItemIsEditable)
            self.assertFalse(page.table.item(row_for(public.memory_id), 0).flags() & Qt.ItemFlag.ItemIsEditable)
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No), patch.object(window, '_run') as run:
                page.table.item(row_for(public.memory_id), 1).setText('Rejected')
                run.assert_not_called()
                self.assertEqual(page.table.item(row_for(public.memory_id), 1).text(), 'Before')
            def run_now(fn, *args, on_finished=None, **kwargs):
                fn(*args)
                if on_finished: on_finished()
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes), patch.object(window, '_run', side_effect=run_now):
                page.table.item(row_for(public.memory_id), 1).setText('After')
            self.assertEqual(next(r for r in controller.list_memories() if r.memory_id == public.memory_id).value, 'After')
            self.assertTrue(page.table.isEnabled())
        finally:
            window.close()

    def test_window_metadata_privacy_and_confirmation_arguments(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        from asher.ui.accessibility import INTERACTIVE
        from asher.ui.controller import PendingAction
        from asher.types import RiskLevel
        controller = _controller(); window = AsherMainWindow(controller)
        try:
            for control in window.findChildren(QWidget):
                if isinstance(control, INTERACTIVE) and not isinstance(control, QHeaderView):
                    self.assertTrue(control.accessibleName(), control.objectName())
                    self.assertTrue(control.accessibleDescription(), control.accessibleName())
            self.assertIn('Local reasoning only', window.privacy_badge.text())
            self.assertNotIn('100%', window.privacy_badge.text())
            pending = PendingAction('confirm', 'delete_file', r'D:\Private\notes.txt', 'Delete selected file', {},
                                    RiskLevel.SENSITIVE, arguments={'path': r'D:\Private\notes.txt', 'token': 'do-not-publish'})
            controller.stage_confirmation(pending); window._refresh_views()
            rendered = json.loads(window.confirmation_page.arguments.toPlainText())
            self.assertEqual(rendered['path'], pending.target)
            self.assertEqual(rendered['token'], '[REDACTED]')
            self.assertEqual(window.confirmation_page.risk.text(), 'SENSITIVE')
            self.assertIsNotNone(controller.pending_action())
            self.assertFalse(controller.approve_pending())
            self.assertIsNotNone(controller.pending_action())
        finally:
            window.close()

    def test_escape_discards_inline_editor_before_global_stop(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        controller = _controller()
        record = controller.create_memory('Project', 'Original', 'goal', 'private')
        window = AsherMainWindow(controller)
        try:
            window.show(); window.select_page('Memory'); self.app.processEvents()
            table = window.memory_page.table
            cell = table.item(0, 1); table.setCurrentItem(cell); table.editItem(cell)
            self.app.processEvents()
            editor = self.app.focusWidget()
            self.assertIsInstance(editor, QLineEdit)
            self.assertTrue(editor.accessibleName())
            editor.setText('Discard this')
            with patch.object(controller, 'stop_current_task') as stop:
                QTest.keyClick(editor, Qt.Key.Key_Escape); self.app.processEvents()
                stop.assert_not_called()
            self.assertEqual(table.item(0, 1).text(), 'Original')
            self.assertEqual(controller.list_memories()[0].memory_id, record.memory_id)
        finally:
            window.close()

    def test_saved_minimal_mode_is_applied_before_prewarmer(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        from asher.ui.web_orb_widget import CompanionOrbHost
        controller = _controller(); controller.update_settings(low_resource_mode=True, offline_only=False)
        with patch('asher.ui.web_orb_widget.web_orb_available', return_value=True), patch.object(CompanionOrbHost, '_create_web_view') as create:
            window = AsherMainWindow(controller)
            try:
                create.assert_not_called()
                self.assertTrue(window.companion_mode.orb._low_resource)
                self.assertTrue(window.home.studio_orb._low_resource)
                self.assertFalse(window.home.companion_male_btn.isEnabled())
            finally:
                window.close()
