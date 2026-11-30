"""ASHER companion presentation presentation and UI wiring."""
from __future__ import annotations
import os
from asher.ui.companion_state import should_use_companion_mode
from typing import Any


class CompanionPresentationMixin:
    """Controller-backed UI operations retained on the main window interface."""

    _manual_companion_mode: bool = False
    _companion_dismissed: bool = False

    def _set_companion_mode(self, enabled: bool, manual: Any = None) -> None:
        if manual is not None:
            self._manual_companion_mode = bool(manual)
            if enabled and manual:
                self._companion_dismissed = False
        elif not enabled:
            self._manual_companion_mode = False

        target = self.companion_mode if enabled else self.workspace
        if self.mode_stack.currentWidget() is target:
            return

        if enabled:
            if hasattr(self.home, "companion_host"):
                self.home.companion_host.pause_rendering()
            self._restore_maximized_after_companion = self.isMaximized()
            self._restore_fullscreen_after_companion = self.isFullScreen()
            self._companion_restore_pending = self.isVisible()
            self.mode_stack.setCurrentWidget(target)
            if self._companion_restore_pending:
                if not self.isFullScreen():
                    self.showFullScreen()
                self._companion_fullscreen_active = True
            return

        self.mode_stack.setCurrentWidget(target)
        if self._companion_restore_pending:
            if self._restore_fullscreen_after_companion:
                self.showFullScreen()
            elif self._restore_maximized_after_companion:
                self.showMaximized()
            else:
                self.showNormal()
        self._companion_fullscreen_active = False
        self._companion_restore_pending = False
        if hasattr(self, "home") and hasattr(self.home, "companion_host") and hasattr(self, "stack") and self.stack.currentWidget() is self.home:
            self.home.companion_host.resume_rendering()

    def leave_command_center(self) -> None:
        """Honor a workspace selection until the current voice turn settles."""
        status = self.controller.status()
        self._companion_dismissed = should_use_companion_mode(
            status.state, bool(status.microphone_active)
        )
        self._set_companion_mode(False)

    def _leave_companion_fullscreen(self) -> bool:
        """Reveal the regular resizable Companion window without ending it."""

        if (
            self.mode_stack.currentWidget() is not self.companion_mode
            or not self.isFullScreen()
        ):
            return False
        if (
            self._restore_maximized_after_companion
            and not self._restore_fullscreen_after_companion
        ):
            self.showMaximized()
        else:
            self.showNormal()
        self._companion_fullscreen_active = False
        return True

    def _toggle_companion_fullscreen(self) -> bool:
        """Toggle F11 presentation mode while preserving the active scene."""

        if self.mode_stack.currentWidget() is not self.companion_mode:
            self._set_companion_mode(True, manual=True)
            return True
        if self.isFullScreen():
            return self._leave_companion_fullscreen()
        self.showFullScreen()
        self._companion_fullscreen_active = True
        return True

    def _sync_mode_for_status(self, status: Any) -> None:
        """Follow authoritative voice/session state without renderer timing coupling."""

        if os.getenv("ASHER_IMMERSIVE_ORB", "1") != "1":
            self._set_companion_mode(False)
            return
        if self._manual_companion_mode:
            # Preserved manual immersive command center entry:
            # Do not kick out to workspace on idle mic ticks!
            return
        show_for_voice = should_use_companion_mode(
            status.state, bool(status.microphone_active)
        )
        if not show_for_voice:
            self._companion_dismissed = False
        self._set_companion_mode(show_for_voice and not self._companion_dismissed)

    def set_companion_appearance(self, appearance: str) -> None:
        clean = "female" if str(appearance).lower() == "female" else "male"
        if hasattr(self.home, "companion_host"):
            self.home.companion_host.set_character(clean)
        if hasattr(self.home, "update_companion_selector"):
            self.home.update_companion_selector(clean)
        if hasattr(self, "settings_page") and hasattr(self.settings_page, "companion_appearance"):
            idx = self.settings_page.companion_appearance.findData(clean)
            if idx >= 0:
                self.settings_page.companion_appearance.setCurrentIndex(idx)
        self._run(
            self.controller.update_settings,
            on_result=self._settings_result,
            companion_appearance=clean,
        )
