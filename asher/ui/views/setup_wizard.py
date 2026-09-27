"""Guided local audio and model setup for ASHER."""
from __future__ import annotations

import array
import math
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QVBoxLayout,
)


@dataclass(frozen=True)
class AudioDevice:
    index: int | None
    name: str
    input_channels: int = 0
    output_channels: int = 0

    @property
    def label(self) -> str:
        if self.index is None:
            return "Automatic device selection"
        channels = []
        if self.input_channels:
            channels.append("input")
        if self.output_channels:
            channels.append("output")
        suffix = f" · {', '.join(channels)}" if channels else ""
        return f"{self.name}{suffix}"


def query_audio_devices(sounddevice_module: Any = None) -> tuple[AudioDevice, ...]:
    """Enumerate readable device names without opening an audio stream."""
    try:
        if sounddevice_module is None:
            import sounddevice as sounddevice_module  # type: ignore[import-not-found]
        devices = sounddevice_module.query_devices()
    except Exception:
        return (AudioDevice(None, "Automatic device selection"),)
    results = [AudioDevice(None, "Automatic device selection")]
    for index, item in enumerate(devices):
        if isinstance(item, dict):
            name = str(item.get("name") or f"Audio device {index}")
            inputs = int(item.get("max_input_channels", 0) or 0)
            outputs = int(item.get("max_output_channels", 0) or 0)
        else:
            name = str(getattr(item, "name", f"Audio device {index}"))
            inputs = int(getattr(item, "max_input_channels", 0) or 0)
            outputs = int(getattr(item, "max_output_channels", 0) or 0)
        if inputs or outputs:
            results.append(AudioDevice(index, name, inputs, outputs))
    return tuple(results)


class _TaskSignals(QObject):
    finished = Signal(str, str)


class _Task(QRunnable):
    def __init__(self, key: str, function):
        super().__init__()
        self.key = key
        self.function = function
        self.signals = _TaskSignals()

    def run(self):
        try:
            result = str(self.function())
        except Exception as error:
            result = f"Not ready · {type(error).__name__}: {error}"
        self.signals.finished.emit(self.key, result)


def play_test_chime(sounddevice_module: Any = None) -> None:
    """Play a short, low-volume three-note local test tone."""
    if sounddevice_module is None:
        import sounddevice as sounddevice_module  # type: ignore[import-not-found]
    sample_rate = 24_000
    notes = ((660, 0.14), (880, 0.14), (990, 0.20))
    pcm = array.array("h")
    for frequency, duration in notes:
        count = int(sample_rate * duration)
        for i in range(count):
            envelope = min(1.0, i / 180.0, (count - i) / 260.0)
            value = math.sin(2 * math.pi * frequency * i / sample_rate) * envelope * 0.14
            pcm.append(int(value * 32767))
        pcm.extend([0] * int(sample_rate * 0.035))
    with sounddevice_module.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16") as stream:
        stream.write(pcm.tobytes())
    return "Played test chime."


class SetupWizard(QDialog):
    """Explicitly opt-in microphone, speaker, and model readiness checks."""

    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.window = window
        self.setWindowTitle("ASHER · Audio and model setup")
        self.setMinimumWidth(520)
        self._monitor = None
        self._monitor_level = 0.0
        self._monitor_lock = threading.Lock()
        self._pool = QThreadPool(self)
        self._tasks = set()
        layout = QVBoxLayout(self)
        intro = QLabel("Welcome to ASHER. Set up your audio, check local models, then try a first command.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.device = QComboBox()
        self.device.setAccessibleName("Microphone for setup test")
        self._devices = query_audio_devices()
        self.refresh_devices()
        layout.addWidget(QLabel("1 · Choose an audio input"))
        layout.addWidget(self.device)

        self.mic_status = QLabel("Microphone test has not started.")
        layout.addWidget(self.mic_status)
        self.mic_level = QProgressBar()
        self.mic_level.setRange(0, 100)
        self.mic_level.setTextVisible(True)
        self.mic_level.setFormat("Input level · %p%")
        self.mic_level.setAccessibleName("Live microphone input level")
        layout.addWidget(self.mic_level)
        mic_buttons = QHBoxLayout()
        self.test_mic = QPushButton("Test Microphone")
        self.test_mic.setCheckable(True)
        self.test_mic.toggled.connect(self.toggle_microphone_test)
        self.test_speaker = QPushButton("Test Speaker")
        self.test_speaker.clicked.connect(self.test_speaker_output)
        self.speaker_status = QLabel("Speaker test has not started.")
        mic_buttons.addWidget(self.test_mic)
        mic_buttons.addWidget(self.test_speaker)
        layout.addLayout(mic_buttons)
        layout.addWidget(self.speaker_status)

        layout.addWidget(QLabel("2 · Model readiness"))
        self.ollama_status = QLabel("Ollama: not checked")
        self.model_status = QLabel("qwen3.5:9b: not checked")
        self.whisper_status = QLabel("Faster-Whisper: not checked")
        for label in (self.ollama_status, self.model_status, self.whisper_status):
            layout.addWidget(label)
        model_buttons = QHBoxLayout()
        self.check_models = QPushButton("Check Model Readiness")
        self.check_models.clicked.connect(self.check_model_readiness)
        model_buttons.addWidget(self.check_models)
        model_buttons.addStretch(1)
        layout.addLayout(model_buttons)

        layout.addWidget(QLabel('3 · Try your first voice task'))
        first = QHBoxLayout()
        self.try_command = QPushButton("Try: Open Calculator")
        self.try_command.setAccessibleDescription("Start listening so you can speak the Open Calculator command through ASHER's normal permission and execution flow.")
        self.try_command.clicked.connect(self.try_first_command)
        first.addWidget(self.try_command)
        first.addStretch(1)
        layout.addLayout(first)
        done = QPushButton("Done")
        done.clicked.connect(self.accept)
        layout.addWidget(done)

        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(50)
        self._meter_timer.timeout.connect(self.refresh_meter)

    def refresh_devices(self):
        selected = self.device.currentData() if hasattr(self, "device") else None
        self.device.clear()
        self._devices = query_audio_devices()
        for item in self._devices:
            self.device.addItem(item.label, item.index)
        index = self.device.findData(selected)
        if index >= 0:
            self.device.setCurrentIndex(index)

    def toggle_microphone_test(self, enabled: bool):
        if not enabled:
            self._stop_microphone()
            self.mic_status.setText("Microphone test stopped.")
            return
        try:
            import sounddevice as sd  # type: ignore[import-not-found]
            selected = self.device.currentData()
            def callback(indata, _frames, _time_info, _status):
                try:
                    samples = indata.ravel()
                    level = math.sqrt(sum(float(value) ** 2 for value in samples) / max(1, len(samples)))
                    with self._monitor_lock:
                        self._monitor_level = max(0.0, min(1.0, level * 4.0))
                except Exception:
                    with self._monitor_lock:
                        self._monitor_level = 0.0
            self._monitor = sd.InputStream(device=selected, channels=1, samplerate=16_000,
                                           blocksize=800, callback=callback)
            self._monitor.start()
            self.mic_status.setText("Listening to live input. Speak to check the input level.")
            self._meter_timer.start()
        except Exception as error:
            self.test_mic.blockSignals(True)
            self.test_mic.setChecked(False)
            self.test_mic.blockSignals(False)
            self.mic_status.setText(f"Microphone unavailable: {type(error).__name__}: {error}")
            self._stop_microphone()

    def _stop_microphone(self):
        self._meter_timer.stop()
        stream, self._monitor = self._monitor, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        with self._monitor_lock:
            self._monitor_level = 0.0
        self.mic_level.setValue(0)

    def refresh_meter(self):
        with self._monitor_lock:
            value = self._monitor_level
        self.mic_level.setValue(round(value * 100))

    def test_speaker_output(self):
        self.test_speaker.setEnabled(False)
        task = _Task("speaker", play_test_chime)
        self._tasks.add(task)
        task.signals.finished.connect(lambda key, result, task=task: self._task_finished(key, result, task))
        self._pool.start(task)

    def check_model_readiness(self):
        self.check_models.setEnabled(False)
        self.ollama_status.setText("Ollama: checking local endpoint…")
        self.model_status.setText("qwen3.5:9b: checking model list…")
        self.whisper_status.setText("Faster-Whisper: loading speech model…")
        task = _Task("models", self._check_models)
        self._tasks.add(task)
        task.signals.finished.connect(lambda key, result, task=task: self._task_finished(key, result, task))
        self._pool.start(task)

    def _check_models(self):
        import json
        companion = getattr(self.window.controller, "companion", None)
        if companion is None:
            return json.dumps({"ollama": "not configured on this controller",
                               "model": "not checked", "whisper": "not checked"})
        configured = "qwen3.5:9b"
        try:
            endpoint = companion.config.ollama_url.rstrip("/") + "/api/tags"
            with urllib.request.urlopen(endpoint, timeout=3) as response:
                payload = json.loads(response.read().decode("utf-8"))
            names = {str(item.get("name", "")) for item in payload.get("models", []) if isinstance(item, dict)}
            model_present = configured in names
            ollama = "connected"
            model = "present" if model_present else f"missing · {configured}"
        except Exception as error:
            ollama = f"not connected · {type(error).__name__}"
            model = "not checked · Ollama unavailable"
        try:
            transcriber = self.window.controller._get_transcriber()
            transcriber.load()
            whisper = "ready" + (f" · {transcriber.config.model_size} / {transcriber.active_device}" if getattr(transcriber, "active_device", None) else "")
        except Exception as error:
            whisper = f"not ready · {type(error).__name__}"
        return json.dumps({"ollama": ollama, "model": model, "whisper": whisper})

    def _task_finished(self, key, result, task=None):
        if task is not None:
            self._tasks.discard(task)
        if key == "speaker":
            self.test_speaker.setEnabled(True)
            self.speaker_status.setText("Speaker: " + result)
            self.speaker_status.setStyleSheet("color: #34d399;" if result.casefold().startswith("played") else "color: #f87171;")
        elif key == "models":
            import json
            try:
                values = json.loads(result)
            except (TypeError, ValueError):
                values = {"ollama": result, "model": "not checked", "whisper": "not checked"}
            self.ollama_status.setText("Ollama: " + values["ollama"])
            self.model_status.setText("qwen3.5:9b: " + values["model"])
            self.whisper_status.setText("Faster-Whisper: " + values["whisper"])
            for label, value in ((self.ollama_status, values["ollama"]),
                                 (self.model_status, values["model"]),
                                 (self.whisper_status, values["whisper"])):
                ready = any(token in value.casefold() for token in ("connected", "present", "ready"))
                label.setStyleSheet("color: #34d399;" if ready else "color: #f87171;")
            self.check_models.setEnabled(True)

    def try_first_command(self):
        self.test_mic.setChecked(False)
        self.mic_status.setText("Say: Hey Asher, open Calculator. The command will use the normal policy and execution flow.")
        try:
            self.window.toggle_listening()
        except Exception as error:
            self.mic_status.setText(f"Could not start listening: {type(error).__name__}: {error}")

    def closeEvent(self, event):  # noqa: N802
        self.test_mic.setChecked(False)
        self._stop_microphone()
        super().closeEvent(event)
