"""Offscreen review controls and future-evaluation fixtures; no network or training."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication,QWidget,QPushButton,QLabel
from PySide6.QtCore import Qt
from asher.ui.views.personal_panel import PersonalLearningPanel
from asher.brain.plans import ProposedPlan


class PersonalReviewUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_review_controls_use_existing_dispatch_and_display_literal_text(self):
        class Window(QWidget):
            def __init__(self):
                super().__init__();self.submit_text_from=Mock()
                self.controller=SimpleNamespace(personal_snapshot=lambda:{'project':'','journal':'off','semantic':'off',
                    'experiences':[{'response':'<img src=x onerror=bad()> literal'}]})
            def _run(self,function,*,on_result=None,on_finished=None):
                if on_result:on_result(function())
                if on_finished:on_finished()
        window=Window();panel=PersonalLearningPanel(window)
        try:
            panel.refresh()
            self.assertIn('<img src=x onerror=bad()>',panel.data.toPlainText())
            panel.field.setCurrentText('name');panel.value.setText('Fixture Owner')
            next(b for b in panel.findChildren(QPushButton) if b.text()=='Review profile change').click()
            window.submit_text_from.assert_called_once_with('set my profile name to Fixture Owner')
            self.assertEqual(panel.status.text(),'Project: global | capture: off | semantic recall: off | training: disabled')
        finally:panel.timer.stop();panel.close();window.close()

    def test_notification_is_plain_local_text_and_does_not_submit_a_command(self):
        class Window(QWidget):
            def __init__(self):
                super().__init__();self.submit_text_from=Mock();self.header_message=QLabel(self)
                self.controller=SimpleNamespace(personal_snapshot=lambda:{},personal_notifications=lambda:('<b>Public reminder</b>',),
                    status=lambda:SimpleNamespace(emergency_stopped=False))
            def _run(self,function,*,on_result=None,on_finished=None):
                if on_result:on_result(function())
                if on_finished:on_finished()
        window=Window();window.show();panel=PersonalLearningPanel(window)
        try:
            panel.notifications()
            self.assertEqual(window.header_message.textFormat(),Qt.TextFormat.PlainText)
            self.assertEqual(window.header_message.text(),'<b>Public reminder</b>')
            banner=window._personal_notification_banner
            self.assertTrue(banner.isVisible())
            self.assertEqual(banner.textFormat(),Qt.TextFormat.PlainText)
            self.assertEqual(banner.text(),'<b>Public reminder</b>')
            self.assertTrue(banner.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
            window.submit_text_from.assert_not_called()
        finally:panel.timer.stop();panel.close();window.close()

    def test_future_evaluator_does_not_run_tools_or_train_and_only_uses_holdout(self):
        path=Path(__file__).resolve().parents[1]/'scripts'/'evaluate_personal_model.py'
        spec=importlib.util.spec_from_file_location('personal_evaluation_fixture',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        provider=SimpleNamespace(plan=Mock(return_value=ProposedPlan('Fixture',response='Preferred answer.')))
        with tempfile.TemporaryDirectory() as temp:
            data=Path(temp)/'pairs.jsonl'
            data.write_text('\n'.join(json.dumps(r) for r in [
                {'prompt':'Not held out','chosen':'Different','split':'train'},
                {'prompt':'Held out','chosen':'Preferred answer.','split':'validation'}]),encoding='utf-8')
            report=module.evaluate('fixture-local',dataset=data,provider=provider)
        self.assertTrue(report['passed']);self.assertFalse(report['training_performed']);self.assertFalse(report['tools_executed'])
        provider.plan.assert_called_once();self.assertEqual(provider.plan.call_args.args[0],'Held out')
