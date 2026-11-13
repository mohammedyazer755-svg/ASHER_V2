"""Live host telemetry collection and HUD bridge for ASHER Command Center."""

from __future__ import annotations

import collections
import concurrent.futures
import ctypes
from dataclasses import dataclass
import json
import logging
import os
import shutil
import subprocess
import time
from typing import Any, Callable, Deque, Dict, List, Optional, Set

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
# Windows Native Performance Counter Helpers (Truthful, Non-Fabricating)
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


def get_windows_ram_percent() -> Optional[int]:
    """Return physical memory usage percentage (0-100) via kernel32, or None if unavailable."""
    if os.name != "nt":
        return None
    try:
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return int(max(0, min(100, stat.dwMemoryLoad)))
    except Exception as exc:
        logger.debug("Failed to read GlobalMemoryStatusEx: %s", exc)
    return None


class WindowsCpuMeter:
    """Instance-bound CPU usage meter using kernel32.GetSystemTimes."""

    def __init__(self) -> None:
        self._last_idle_time = 0
        self._last_kernel_time = 0
        self._last_user_time = 0

    def get_cpu_percent(self) -> Optional[int]:
        """Return CPU utilization percentage (0-100), or None if baseline/unavailable."""
        if os.name != "nt":
            return None
        try:
            idle = _FILETIME()
            kernel = _FILETIME()
            user = _FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return None

            idle_val = _filetime_to_int(idle)
            kernel_val = _filetime_to_int(kernel)
            user_val = _filetime_to_int(user)

            if self._last_idle_time == 0:
                self._last_idle_time = idle_val
                self._last_kernel_time = kernel_val
                self._last_user_time = user_val
                return None

            d_idle = idle_val - self._last_idle_time
            d_kernel = kernel_val - self._last_kernel_time
            d_user = user_val - self._last_user_time

            self._last_idle_time = idle_val
            self._last_kernel_time = kernel_val
            self._last_user_time = user_val

            total = d_kernel + d_user
            if total <= 0:
                return 0
            pct = int(100.0 * (total - d_idle) / total)
            return int(max(0, min(100, pct)))
        except Exception as exc:
            logger.debug("Failed to read GetSystemTimes: %s", exc)
        return None


def get_windows_gpu_percent(timeout_s: float = 0.5) -> Optional[int]:
    """Query NVIDIA GPU utilization % via nvidia-smi with bounded timeout, or None if unavailable."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            text=True,
            timeout=timeout_s,
            creationflags=0x08000000 if os.name == "nt" else 0,  # CREATE_NO_WINDOW
        )
        first_line = out.strip().splitlines()[0]
        return int(max(0, min(100, int(first_line))))
    except Exception as exc:
        logger.debug("Failed to read GPU via nvidia-smi: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Bi-Directional QWebChannel Surface for the Holographic Command Center
# ---------------------------------------------------------------------------

ALLOWED_HUD_ACTIONS: Set[str] = frozenset({
    "toggle_mic",
    "toggle_workspace",
    "exit_command_center",
    "emergency_stop",
    "pause_task",
    "toggle_fullscreen",
    "minimize",
    "settings",
    "open_settings",
    "navigate",
    "nav_home",
    "nav_code",
    "nav_layers",
    "nav_brain",
    "nav_metrics",
    "nav_folder",
    "nav_tools",
    "focus_text_chat",
    "toggle_display_mode",
    "open_notifications",
    "toggle_audio_wave",
    "open_capabilities",
    "submit_text",
})

MAX_PAYLOAD_CHARS = 256


if QT_AVAILABLE:

    class AsherHudBridge(QObject):
        """Bi-directional presentation and control surface for the Holographic HUD."""

        telemetryUpdated = Signal(str)
        activeTaskUpdated = Signal(str)
        agentOrchestrationUpdated = Signal(str)
        recentActivityUpdated = Signal(str)
        speechUpdated = Signal(str, str)
        systemCoreUpdated = Signal(str)
        privacyUpdated = Signal(str)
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
            clean_action = str(action or "").strip()
            if clean_action not in ALLOWED_HUD_ACTIONS:
                logger.warning("HUD action rejected: unapproved action name (length: %d)", len(clean_action))
                return

            limit = 4000 if clean_action == 'submit_text' else MAX_PAYLOAD_CHARS
            if len(payload) > limit:
                logger.warning(
                    "HUD action payload rejected: exceeds max length (%d > %d)",
                    len(payload),
                    limit,
                )
                return

            # Log action without leaking sensitive raw payload text
            logger.info("HUD action triggered: %s (payload length: %d)", clean_action, len(payload))
            self.actionTriggered.emit(clean_action, payload)
            handler = self._action_handlers.get(clean_action)
            if handler:
                try:
                    handler(payload)
                except Exception as exc:
                    logger.error("Error executing HUD action %s: %s", clean_action, exc)

        @Slot(str)
        def clientReady(self, version: str) -> None:
            """Called by HUD JS when DOM and shaders are loaded and ready."""
            logger.info("HUD Web Client ready (version: %s)", version[:16])

        def push_telemetry(
            self,
            cpu: Optional[int],
            ram: Optional[int],
            gpu: Optional[int],
            waveform: Optional[List[int]] = None,
        ) -> None:
            """Send live telemetry to the HUD, preserving None for unavailable metrics."""
            data = {
                "cpu": cpu if cpu is not None else None,
                "ram": ram if ram is not None else None,
                "gpu": gpu if gpu is not None else None,
                "waveform": waveform if waveform is not None else [],
            }
            self.telemetryUpdated.emit(json.dumps(data))

        def push_system_core(
            self,
            local_engine: str = "Standby",
            cloud_engine: str = "Disabled",
            voice: str = "Standby",
            windows: str = "Ready",
            supervisor: str = "Idle",
        ) -> None:
            """Send truthful subsystem statuses to System Core panel."""
            data = {
                "local_engine": local_engine,
                "cloud_engine": cloud_engine,
                "voice": voice,
                "windows": windows,
                "supervisor": supervisor,
            }
            self.systemCoreUpdated.emit(json.dumps(data))

        def push_privacy(self, label: str) -> None:
            """Send truthful privacy status label to HUD canopy/core."""
            self.privacyUpdated.emit(str(label or "LOCAL ONLY")[:64])

        def push_active_task(
            self,
            title: str,
            timer_text: str,
            steps: List[Dict[str, Any]],
            progress_pct: Optional[int],
        ) -> None:
            """Update active task card with real measured steps or clean empty state."""
            data = {
                "title": title or "No Active Task",
                "timer": timer_text or "--:--",
                "steps": steps,
                "progress": max(0, min(100, progress_pct)) if progress_pct is not None else None,
            }
            self.activeTaskUpdated.emit(json.dumps(data))

        def push_orchestration(self, agents: List[Dict[str, Any]]) -> None:
            """Update agent orchestration panel with actual agent states."""
            self.agentOrchestrationUpdated.emit(json.dumps(agents))

        def push_recent_activity(self, items: List[Dict[str, Any]]) -> None:
            """Update recent activity panel with real audit records."""
            self.recentActivityUpdated.emit(json.dumps(items))

        def push_speech(self, header: str, text: str) -> None:
            """Push spoken text to speech banner (clearing if empty)."""
            self.speechUpdated.emit(str(header or "")[:64], str(text or "")[:500])


    class HudTelemetryPoller(QObject):
        """Asynchronous host telemetry poller offloading system calls from the Qt GUI thread."""

        telemetryCollected = Signal(object, object, object, list)

        def __init__(self, bridge: AsherHudBridge, parent: Optional[QObject] = None) -> None:
            super().__init__(parent)
            self._bridge = bridge
            self._cpu_meter = WindowsCpuMeter()
            self._history: Deque[int] = collections.deque(maxlen=24)
            self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            self._timer = QTimer(self)
            self._timer.setInterval(1200)  # 1.2 seconds
            self._timer.timeout.connect(self._schedule_poll)
            self.telemetryCollected.connect(self._on_telemetry_collected)
            self._running = False
            self._future: Optional[concurrent.futures.Future] = None

        @property
        def is_running(self) -> bool:
            return self._running

        def start(self) -> None:
            if not self._running:
                self._running = True
                self._timer.start()
                self._schedule_poll()

        def stop(self) -> None:
            self._running = False
            self._timer.stop()
            if self._future and not self._future.done():
                self._future.cancel()
            self._future = None

        def _schedule_poll(self) -> None:
            if not self._running:
                return
            if self._future and not self._future.done():
                # Avoid queuing multiple overlapping queries if previous one is running
                return
            self._future = self._executor.submit(self._worker_collect)

        def _worker_collect(self) -> None:
            if not self._running:
                return
            try:
                ram = get_windows_ram_percent()
                cpu = self._cpu_meter.get_cpu_percent()
                gpu = get_windows_gpu_percent(timeout_s=0.45)
                # Dispatch safely back onto Qt thread via signal
                self.telemetryCollected.emit(cpu, ram, gpu, list(self._history))
            except Exception as exc:
                logger.debug("Telemetry worker collection error: %s", exc)

        def _on_telemetry_collected(
            self,
            cpu: Optional[int],
            ram: Optional[int],
            gpu: Optional[int],
            _old_history: list,
        ) -> None:
            if not self._running:
                return
            # Record CPU (or average available) into real history buffer
            sample = cpu if cpu is not None else (ram if ram is not None else 0)
            self._history.append(sample)
            self._bridge.push_telemetry(cpu, ram, gpu, list(self._history))

        def shutdown(self) -> None:
            self.stop()
            self._executor.shutdown(wait=False, cancel_futures=True)

else:
    class AsherHudBridge:  # type: ignore[no-redef]
        pass

    class HudTelemetryPoller:  # type: ignore[no-redef]
        pass
