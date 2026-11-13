"""Capture script for ASHER Cinematic Command Center.

Produces:
1. Truthful production standby state (idle, zero-audio, no task).
2. Explicitly labeled active voice/presentation fixture (when --fixture is passed).
"""

import argparse
import os
import sys
from pathlib import Path
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Native OpenGL on Windows
os.environ.setdefault("QT_OPENGL", "desktop")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from asher.core.state import AssistantState
from asher.ui.controller import DesktopController
from asher.ui.window import AsherMainWindow


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture Cinematic Command Center screenshot")
    parser.add_argument(
        "--fixture",
        action="store_true",
        help="Capture controlled speaking/active presentation fixture rather than production idle state",
    )
    args = parser.parse_args()

    app = QApplication.instance() or QApplication(sys.argv)
    controller = DesktopController()
    window = AsherMainWindow(controller)
    window.resize(1920, 1080)
    window.show()

    out_dir = Path("docs/ui/screenshots")
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.fixture:
        target_dialogue = (
            "Implementing the UI revamp now. I've updated the core components "
            "and the radiant orb. Running tests to verify everything works as expected..."
        )
        speaking_status = replace(
            controller.status(),
            state=AssistantState.SPEAKING,
            microphone_active=True,
            message=target_dialogue,
        )
        controller.status = lambda: speaking_status
        window._refresh_status()
        window._set_companion_mode(True, manual=True)
        host = window.companion_mode.orb
        host.set_overlay_text("/// ASHER", target_dialogue)
        target_path = out_dir / "asher_command_center_presentation_fixture.png"
    else:
        # Truthful production standby state with zero audio and no fake tasks
        window._refresh_status()
        window._set_companion_mode(True, manual=True)
        host = window.companion_mode.orb
        target_path = out_dir / "asher_command_center_cinematic.png"

    def do_capture() -> None:
        try:
            import ctypes
            hwnd = int(window.winId())
            ctypes.windll.user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        window.raise_()
        window.activateWindow()
        app.processEvents()
        screen = app.primaryScreen()
        if screen is not None and window.winId():
            pm = screen.grabWindow(window.winId())
        elif host._view is not None:
            pm = host._view.grab()
        else:
            pm = window.grab()
        pm.save(str(target_path), "PNG")
        print(f"Captured screenshot to: {target_path} ({pm.width()}x{pm.height()})")
        window.close()
        app.quit()

    # Allow 3.5 seconds for shaders and WebGL scene to fully initialize and render
    QTimer.singleShot(3500, do_capture)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
