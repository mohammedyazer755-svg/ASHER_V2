"""Official screenshot capture for ASHER Cinematic Command Center."""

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
    app = QApplication.instance() or QApplication(sys.argv)
    controller = DesktopController()
    window = AsherMainWindow(controller)
    window.resize(1920, 1080)
    window.show()

    # Configure controller to active voice dialogue state matching target image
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

    # Enter Cinematic Command Center Mode
    window._set_companion_mode(True)
    host = window.companion_mode.orb
    host.set_overlay_text("/// ASHER", target_dialogue)

    out_dir = Path("docs/ui/screenshots")
    out_dir.mkdir(parents=True, exist_ok=True)
    target_path = out_dir / "asher_command_center_cinematic.png"

    def do_capture() -> None:
        pm = host._view.grab() if host._view is not None else window.grab()
        pm.save(str(target_path), "PNG")
        print(f"Captured screenshot to: {target_path} ({pm.width()}x{pm.height()})")
        window.close()
        app.quit()

    # Allow 3.5 seconds for shaders and WebGL scene to fully initialize and animate
    QTimer.singleShot(3500, do_capture)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
