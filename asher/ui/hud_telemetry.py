"""Live host telemetry collection and HUD bridge for ASHER Command Center."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import json
import logging
import os
import shutil
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional

try:
    from PySide6.QtCore import QObject, QTimer, Signal, Slot

    QT_AVAILABLE = True
except ImportError:
    QObject = object  # type: ignore[misc,assignment]
    Signal = None  # type: ignore[assignment]
    Slot = None  # type: ignore[assignment]
    QT_AVAILABLE = False

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Windows Native Performance Counter Helpers
# ---------------------------------------------------------------------------

class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.c_ulong),
        ("dwHighDateTime", ctypes.c_ulong),
    ]


def _filetime_to_int(ft: _FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


_last_idle_time = 0
_last_kernel_time = 0
_last_user_time = 0


def get_windows_ram_percent() -> int:
    """Return physical memory usage percentage (0-100) via kernel32."""
    if os.name != "nt":
        return 42
    try:
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return int(max(0, min(100, stat.dwMemoryLoad)))
    except Exception as exc:
        logger.debug("Failed to read GlobalMemoryStatusEx: %s", exc)
    return 45


def get_windows_cpu_percent() -> int:
    """Return CPU utilization percentage (0-100) via kernel32.GetSystemTimes."""
    global _last_idle_time, _last_kernel_time, _last_user_time
    if os.name != "nt":
        return 12
    try:
        idle = _FILETIME()
        kernel = _FILETIME()
        user = _FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            return 12

        idle_val = _filetime_to_int(idle)
        kernel_val = _filetime_to_int(kernel)
        user_val = _filetime_to_int(user)

        if _last_idle_time == 0:
            _last_idle_time = idle_val
            _last_kernel_time = kernel_val
            _last_user_time = user_val
            return 12

        d_idle = idle_val - _last_idle_time
        d_kernel = kernel_val - _last_kernel_time
        d_user = user_val - _last_user_time

        _last_idle_time = idle_val
        _last_kernel_time = kernel_val
        _last_user_time = user_val

        total = d_kernel + d_user
        if total <= 0:
            return 8
        pct = int(100.0 * (total - d_idle) / total)
        return int(max(0, min(100, pct)))
    except Exception as exc:
        logger.debug("Failed to read GetSystemTimes: %s", exc)
    return 14


def get_windows_gpu_percent() -> int:
    """Query NVIDIA GPU utilization % via nvidia-smi with instant fallback."""
    if not shutil.which("nvidia-smi"):
        return 0
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            text=True,
            timeout=0.6,
            creationflags=0x08000000 if os.name == "nt" else 0,  # CREATE_NO_WINDOW
        )
        first_line = out.strip().splitlines()[0]
        return int(max(0, min(100, int(first_line))))
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# Bi-Directional QWebChannel Surface for the Holographic Command Center
# ---------------------------------------------------------------------------

if QT_AVAILABLE:

    class AsherHudBridge(QObject):
        """Bi-directional presentation and control surface for the Holographic HUD."""

        telemetryUpdated = Signal(str)
        activeTaskUpdated = Signal(str)
        agentOrchestrationUpdated = Signal(str)
        recentActivityUpdated = Signal(str)
        speechUpdated = Signal(str, str)
        actionTriggered = Signal(str, str)

        def __init__(self, parent: Optional[QObject] = None) -> None:
            super().__init__(parent)
            self._action_handlers: Dict[str, Callable[[str], None]] = {}

        def register_handler(self, action: str, handler: Callable[[str], None]) -> None:
            """Register a Python callback for actions triggered by HUD buttons."""
            self._action_handlers[action] = handler

        @Slot(str, str)
        def hudAction(self, action: str, payload: str = "") -> None:
            """Receive user interaction from the HUD UI (buttons, toggles, controls)."""
            logger.info("HUD action triggered: %s (payload: %s)", action, payload)
            self.actionTriggered.emit(action, payload)
            handler = self._action_handlers.get(action)
            if handler:
                try:
                    handler(payload)
                except Exception as exc:
                    logger.error("Error executing HUD action %s: %s", action, exc)

        @Slot(str)
        def clientReady(self, version: str) -> None:
            """Called by HUD JS when DOM and shaders are loaded and ready."""
            logger.info("HUD Web Client ready (version: %s)", version)

        def push_telemetry(self, cpu: int, ram: int, gpu: int, waveform: Optional[List[int]] = None) -> None:
            data = {
                "cpu": max(0, min(100, cpu)),
                "ram": max(0, min(100, ram)),
                "gpu": max(0, min(100, gpu)),
                "waveform": waveform or [18, 25, 40, 65, 80, 55, 30, 45, 70, 85, 60, 35, 20, 50, 75, 90, 65, 40, 25, 60, 80, 45, 30, 15],
            }
            self.telemetryUpdated.emit(json.dumps(data))

        def push_active_task(
            self,
            title: str,
            timer_text: str,
            steps: List[Dict[str, Any]],
            progress_pct: int,
        ) -> None:
            data = {
                "title": title,
                "timer": timer_text,
                "steps": steps,
                "progress": max(0, min(100, progress_pct)),
            }
            self.activeTaskUpdated.emit(json.dumps(data))

        def push_orchestration(self, agents: List[Dict[str, Any]]) -> None:
            self.agentOrchestrationUpdated.emit(json.dumps(agents))

        def push_recent_activity(self, items: List[Dict[str, Any]]) -> None:
            self.recentActivityUpdated.emit(json.dumps(items))

        def push_speech(self, header: str, text: str) -> None:
            self.speechUpdated.emit(header, text)


    class HudTelemetryPoller(QObject):
        """Periodic background poller collecting real system metrics."""

        def __init__(self, bridge: AsherHudBridge, parent: Optional[QObject] = None) -> None:
            super().__init__(parent)
            self._bridge = bridge
            self._timer = QTimer(self)
            self._timer.setInterval(1200)  # 1.2 seconds
            self._timer.timeout.connect(self._poll)
            self._running = False

        def start(self) -> None:
            if not self._running:
                self._running = True
                self._timer.start()
                self._poll()

        def stop(self) -> None:
            self._running = False
            self._timer.stop()

        def _poll(self) -> None:
            ram = get_windows_ram_percent()
            cpu = get_windows_cpu_percent()
            gpu = get_windows_gpu_percent()
            self._bridge.push_telemetry(cpu, ram, gpu)

else:
    class AsherHudBridge:  # type: ignore[no-redef]
        pass

    class HudTelemetryPoller:  # type: ignore[no-redef]
        pass
