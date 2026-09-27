from __future__ import annotations

import os
import subprocess
import sys
import unittest
from unittest.mock import MagicMock
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication, QWidget

from asher.ui.views.setup_wizard import SetupWizard, play_test_chime, query_audio_devices


class SetupWizardAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_device_query_uses_names_and_only_lists_audio_endpoints(self):
        sd = MagicMock()
        sd.query_devices.return_value = [
            {"name": "USB Studio Mic", "max_input_channels": 2, "max_output_channels": 0},
            {"name": "Headphones", "max_input_channels": 0, "max_output_channels": 2},
            {"name": "Unused endpoint", "max_input_channels": 0, "max_output_channels": 0},
        ]
        devices = query_audio_devices(sd)
        self.assertEqual([device.name for device in devices], [
            "Automatic device selection", "USB Studio Mic", "Headphones",
        ])
        self.assertIn("USB Studio Mic", devices[1].label)
        self.assertEqual(devices[1].index, 0)

    def test_speaker_chime_writes_bounded_non_silent_pcm(self):
        sd = MagicMock()
        stream = MagicMock()
        sd.RawOutputStream.return_value.__enter__.return_value = stream
        play_test_chime(sd)
        sd.RawOutputStream.assert_called_once_with(samplerate=24000, channels=1, dtype="int16")
        pcm = stream.write.call_args.args[0]
        self.assertGreater(len(pcm), 10000)
        self.assertTrue(any(pcm))

    def test_first_command_walkthrough_starts_voice_runtime_with_spoken_prompt(self):
        window = QWidget()
        window.controller = SimpleNamespace()
        window.toggle_listening = MagicMock()
        wizard = SetupWizard(window)
        wizard.try_first_command()
        window.toggle_listening.assert_called_once_with()
        self.assertIn("Hey Asher, open Calculator", wizard.mic_status.text())
        wizard.close()
        window.close()

    def test_web_chat_sets_software_fallback_flags_for_offscreen_platform(self):
        source = (
            "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; "
            "import asher.ui.web_chat_widget; "
            "assert '--disable-gpu' in os.environ['QTWEBENGINE_CHROMIUM_FLAGS']; "
            "assert '--disable-gpu-compositing' in os.environ['QTWEBENGINE_CHROMIUM_FLAGS']; "
            "assert '--use-angle=swiftshader' in os.environ['QTWEBENGINE_CHROMIUM_FLAGS']; "
            "assert os.environ['QT_OPENGL']=='software'"
        )
        env = dict(os.environ)
        env.pop("QTWEBENGINE_CHROMIUM_FLAGS", None)
        env.pop("QT_OPENGL", None)
        result = subprocess.run([sys.executable, "-B", "-c", source], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
