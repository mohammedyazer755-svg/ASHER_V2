import unittest
from unittest.mock import MagicMock

from asher.core.state import AssistantState
from asher.ui.home_robot_widget import HomeRobotWidget, QT_AVAILABLE

if QT_AVAILABLE:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication

    _APP = QApplication.instance() or QApplication([])
else:
    _APP = None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is required for HomeRobotWidget tests")
class HomeRobotWidgetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.widget = HomeRobotWidget()

    def tearDown(self) -> None:
        self.widget.deleteLater()

    def test_initial_properties(self) -> None:
        self.assertEqual(self.widget.state, AssistantState.STANDBY)
        self.assertEqual(self.widget._audio_level, 0.0)
        self.assertTrue(self.widget._timer.isActive())
        self.assertEqual(self.widget.minimumWidth(), 250)
        self.assertEqual(self.widget.minimumHeight(), 250)

    def test_state_transitions(self) -> None:
        states = [
            AssistantState.LISTENING,
            AssistantState.TRANSCRIBING,
            AssistantState.THINKING,
            AssistantState.SPEAKING,
            AssistantState.ERROR,
            AssistantState.STANDBY,
        ]
        for state in states:
            self.widget.set_state(state)
            self.assertEqual(self.widget.state, state)
            palette = self.widget._resolve_palette()
            self.assertIn("primary", palette)
            self.assertIn("metal_body", palette)
            self.assertIn("glow", palette)

    def test_audio_level_clamping(self) -> None:
        self.widget.set_audio_level(0.42)
        self.assertAlmostEqual(self.widget._audio_level, 0.42)

        self.widget.set_audio_level(-1.0)
        self.assertEqual(self.widget._audio_level, 0.0)

        self.widget.set_audio_level(2.5)
        self.assertEqual(self.widget._audio_level, 1.0)

        self.widget.set_audio_level("invalid")  # type: ignore
        self.assertEqual(self.widget._audio_level, 0.0)

    def test_reduced_motion_and_animation_intensity(self) -> None:
        self.widget.set_reduced_motion(True)
        self.assertTrue(self.widget._reduced_motion)
        self.widget.set_reduced_motion(False)
        self.assertFalse(self.widget._reduced_motion)

        self.widget.set_animation_intensity(0.5)
        self.assertAlmostEqual(self.widget._animation_intensity, 0.5)
        self.widget.set_animation_intensity(-0.2)
        self.assertEqual(self.widget._animation_intensity, 0.0)
        self.widget.set_animation_intensity(1.8)
        self.assertEqual(self.widget._animation_intensity, 1.0)

    def test_headless_paint_execution(self) -> None:
        """Verify that painting executes smoothly across sizes and states without error."""
        image = QImage(400, 400, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.black)
        self.widget.resize(400, 400)

        painter = QPainter(image)
        try:
            for state in (
                AssistantState.STANDBY,
                AssistantState.LISTENING,
                AssistantState.TRANSCRIBING,
                AssistantState.THINKING,
                AssistantState.SPEAKING,
                AssistantState.ERROR,
            ):
                self.widget.set_state(state)
                self.widget._advance()
                self.widget.paintEvent(MagicMock())
        finally:
            painter.end()

    def test_lifecycle_timer_management(self) -> None:
        self.widget.show()
        self.assertTrue(self.widget._timer.isActive())
        self.widget.hide()
        self.assertFalse(self.widget._timer.isActive())
        self.widget.show()
        self.assertTrue(self.widget._timer.isActive())


if __name__ == "__main__":
    unittest.main()
