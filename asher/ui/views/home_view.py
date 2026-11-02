"""ASHER home view presentation and UI wiring."""
from __future__ import annotations
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QButtonGroup,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from asher.core.state import AssistantState
from asher.ui.controller import DesktopSettings
from asher.ui.home_companion_widget import HomeCompanionHost
from asher.ui.orb_widget import visual_for_state
from asher.ui.web_orb_widget import CompanionOrbHost
from typing import Any
from .base_page import _label
from .widgets import CapabilityCard, MicActionButton, OrbStage

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class VoiceMeter(QWidget):
    """Compact level visualization driven only by the real microphone scalar."""

    _PATTERN = (
        0.32, 0.52, 0.78, 0.44, 0.68, 0.91, 0.58,
        0.83, 0.39, 0.71, 1.00, 0.64, 0.88, 0.47,
        0.74, 0.56, 0.92, 0.61, 0.81, 0.42, 0.67,
        0.86, 0.51, 0.76, 0.37, 0.70, 0.48, 0.63,
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._level = 0.0
        self._active = False
        self.setMinimumHeight(52)
        self.setMaximumHeight(52)
        self.setAccessibleName("Real microphone activity meter")

    def set_level(self, level: Any) -> None:
        try:
            value = float(level)
        except (TypeError, ValueError, OverflowError):
            value = 0.0
        self._level = max(0.0, min(1.0, value))
        self.setAccessibleDescription(
            f"Microphone {'active' if self._active else 'standby'}, "
            f"normalized activity {self._level:.2f}"
        )
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect().adjusted(9, 8, -9, -8)
        gradient = QLinearGradient(rect.left(), 0, rect.right(), 0)
        gradient.setColorAt(0.0, QColor("#D94AEF"))
        gradient.setColorAt(0.48, QColor("#92bdb2"))
        gradient.setColorAt(1.0, QColor("#92bdb2"))
        brush = QBrush(gradient)

        if not self._active:
            # A quiet line means standby. It is deliberately not presented
            # as microphone activity.
            pen = QPen(brush, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            y = rect.center().y()
            painter.drawLine(rect.left(), y, rect.right(), y)
            return

        count = len(self._PATTERN)
        gap = 3.0
        width = max(1.7, (rect.width() - gap * (count - 1)) / count)
        activity = max(0.0, min(1.0, self._level))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(brush)
        for index, shape in enumerate(self._PATTERN):
            amount = 0.07 + activity * shape * 0.93
            bar_height = max(4.0, rect.height() * min(1.0, amount))
            x = rect.left() + index * (width + gap)
            y = rect.center().y() - bar_height / 2.0
            painter.drawRoundedRect(
                x,
                y,
                width,
                bar_height,
                width / 2.0,
                width / 2.0,
            )


class HomePage(QWidget):
    """Reference-inspired glass Home screen backed only by truthful ASHER state."""

    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__()
        self.window = window

        self._layout_mode = ""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("homeScroll")
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        root_layout.addWidget(self.scroll)

        self.canvas = QWidget()
        self.canvas.setObjectName("homeCanvas")
        self.canvas.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Ignored,
        )
        self.scroll.setWidget(self.canvas)

        self.body = QVBoxLayout(self.canvas)
        self.body.setContentsMargins(8, 4, 8, 8)
        self.body.setSpacing(11)

        hero = QFrame()
        self.hero = hero
        hero.setObjectName("hero")
        hero.setMinimumHeight(438)
        hero_layout = QGridLayout(hero)
        self.hero_layout = hero_layout
        hero_layout.setContentsMargins(28, 24, 22, 24)
        hero_layout.setHorizontalSpacing(18)
        hero_layout.setVerticalSpacing(18)

        # Left: product identity, truthful state and primary actions.
        intro = QVBoxLayout()
        intro.setSpacing(8)
        intro.addStretch()
        self.eyebrow = _label(
            "YOUR COMPANION  /  ON YOUR TERMS",
            "eyebrow",
        )
        self.eyebrow.setWordWrap(False)
        intro.addWidget(self.eyebrow)
        self.eyebrow.hide()

        intro.addWidget(_label("Hello.\nWhat’s next?", "studioTitle"))

        intro.addWidget(_label("Your personal companion", "studioSubtitle"))
        intro.addWidget(
            _label(
                "Ask a question, open an app, or talk through an idea. "
                "Start with Hey Asher.",
                "heroDescription",
            )
        )

        self.state = _label("STANDBY", "heroState")
        intro.addWidget(self.state)
        self.status = _label("", "heroMessage")
        self.status.hide()

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.hero_action_row = action_row
        self.listen_button = QPushButton("Start listening")
        self.listen_button.setObjectName("primary")
        self.listen_button.setAccessibleName("Talk to Asher")
        self.listen_button.setAccessibleDescription("Start or stop the selected microphone mode.")
        self.listen_button.clicked.connect(window.activate_voice_action)
        self.listen_button.pressed.connect(window.begin_voice_action)
        self.listen_button.released.connect(window.end_voice_action)
        action_row.addWidget(self.listen_button)

        self.voice_mode_group = QButtonGroup(self)
        self.voice_mode_group.setExclusive(True)
        self.dashboard_hands_free_mode = QPushButton("Hands-free (Wake Word)")
        self.dashboard_ptt_mode = QPushButton("Push-to-Talk (Hold Space)")
        for mode, button in (("hands_free", self.dashboard_hands_free_mode), ("push_to_talk", self.dashboard_ptt_mode)):
            button.setCheckable(True)
            button.setAccessibleName("Hands-free wake word mode" if mode == "hands_free" else "Push-to-Talk hold Space mode")
            button.setAccessibleDescription("Listen for Hey Asher." if mode == "hands_free" else "Hold Space or the microphone button to record; release to send.")
            button.toggled.connect(lambda checked, selected=mode: window.set_voice_mode(selected) if checked else None)
            self.voice_mode_group.addButton(button)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.dashboard_hands_free_mode)
        mode_row.addWidget(self.dashboard_ptt_mode)
        intro.addLayout(mode_row)
        self.dashboard_hands_free_mode.setChecked(window._voice_mode == "hands_free")
        self.dashboard_ptt_mode.setChecked(window._voice_mode == "push_to_talk")

        conversation_button = QPushButton("Open conversation")
        conversation_button.setObjectName("secondaryAction")
        conversation_button.clicked.connect(lambda: window.select_page("Conversation"))
        action_row.addWidget(conversation_button)
        action_row.addStretch()
        intro.addLayout(action_row)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        self.mic = _label("MIC | standby", "miniChip")
        self.voice = _label("VOICE | loading", "miniChip")
        self.provider = _label("MODE | local", "miniChip")
        for chip in (self.mic, self.voice, self.provider):
            chip.setWordWrap(False)
        chip_row.addWidget(self.mic)
        chip_row.addWidget(self.voice)
        chip_row.addWidget(self.provider)
        chip_row.addStretch()
        intro.addLayout(chip_row)
        for chip in (self.mic, self.voice, self.provider):
            chip.hide()

        self.last_reply = _label("", "replyPreview")
        self._last_reply_text = ""
        self.last_reply.setWordWrap(False)
        self.last_reply.setMaximumHeight(40)
        self.last_reply.setAccessibleName("Latest ASHER reply")
        self.last_reply.setVisible(False)
        intro.addStretch()

        intro_host = QWidget()
        self.intro_host = intro_host
        intro_host.setLayout(intro)
        intro_host.setMinimumWidth(286)
        intro_host.setMaximumWidth(390)

        # Centre: approved companion presentation inside the hero stage.
        orb_frame = OrbStage()
        self.orb_frame = orb_frame
        orb_layout = QVBoxLayout(orb_frame)
        orb_layout.setContentsMargins(0, 6, 0, 0)
        orb_layout.setSpacing(4)

        # Compact, elegant segmented companion selector
        selector_shell = QFrame()
        selector_shell.setObjectName("companionSelectorShell")
        selector_shell_layout = QHBoxLayout(selector_shell)
        selector_shell_layout.setContentsMargins(0, 0, 0, 0)
        selector_shell_layout.setSpacing(0)
        selector_shell_layout.addStretch()

        selector_pill = QFrame()
        selector_pill.setObjectName("companionSelectorPill")
        pill_layout = QHBoxLayout(selector_pill)
        pill_layout.setContentsMargins(6, 3, 6, 3)
        pill_layout.setSpacing(4)

        sel_lbl = _label("COMPANION", "companionSelectorLabel")
        sel_lbl.setWordWrap(False)
        pill_layout.addWidget(sel_lbl)

        self.companion_male_btn = QPushButton("♂ Male")
        self.companion_male_btn.setObjectName("companionSelectorBtn")
        self.companion_male_btn.setCheckable(True)
        self.companion_male_btn.setChecked(True)
        self.companion_male_btn.clicked.connect(lambda: self.window.set_companion_appearance("male"))
        pill_layout.addWidget(self.companion_male_btn)

        self.companion_female_btn = QPushButton("♀ Female")
        self.companion_female_btn.setObjectName("companionSelectorBtn")
        self.companion_female_btn.setCheckable(True)
        self.companion_female_btn.setChecked(False)
        self.companion_female_btn.clicked.connect(lambda: self.window.set_companion_appearance("female"))
        pill_layout.addWidget(self.companion_female_btn)

        selector_shell_layout.addWidget(selector_pill)
        selector_shell_layout.addStretch()
        orb_layout.addWidget(selector_shell, 0)

        self.companion_host = HomeCompanionHost(orb_frame)
        self.orb = self.companion_host
        self.orb.set_cinematic_mode(True)
        self.orb.set_transparent_canvas(True)
        self.orb.setMinimumSize(250, 250)
        self.orb.setMaximumSize(560, 560)
        self.orb.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.scene_stack = QStackedWidget()
        self.studio_orb = CompanionOrbHost(orb_frame)
        self.studio_orb.set_overlay_text("", "")
        self.scene_stack.addWidget(self.studio_orb)
        self.scene_stack.addWidget(self.companion_host)
        orb_layout.addWidget(self.scene_stack, 1)
        self.orb_choice = QPushButton("Orb")
        self.orb_choice.setObjectName("companionSelectorBtn")
        self.orb_choice.setCheckable(True)
        self.orb_choice.setChecked(False)
        self.scene_stack.setCurrentWidget(self.companion_host)
        pill_layout.insertWidget(1, self.orb_choice)
        self.orb_choice.clicked.connect(lambda: self._select_scene(False))
        self.companion_male_btn.clicked.connect(lambda: self._select_scene(True))
        self.companion_female_btn.clicked.connect(lambda: self._select_scene(True))

        # Right: live status only — no fake analytics.
        voice_panel = QFrame()
        self.voice_panel = voice_panel
        voice_panel.setObjectName("voicePanel")
        panel = QVBoxLayout(voice_panel)
        self.voice_layout = panel
        panel.setContentsMargins(17, 16, 17, 16)
        panel.setSpacing(8)

        voice_header = QHBoxLayout()
        live_voice = _label("LIVE VOICE", "panelKicker")
        live_voice.setWordWrap(False)
        voice_header.addWidget(live_voice)
        voice_header.addStretch()
        input_badge = _label("REAL INPUT", "panelBadge")
        input_badge.setWordWrap(False)
        voice_header.addWidget(input_badge)
        panel.addLayout(voice_header)
        self.voice_title = _label("Runtime status", "panelTitle")
        panel.addWidget(self.voice_title)

        self.command_state = _label("STANDBY", "panelState")
        panel.addWidget(self.command_state)
        self.command_message = _label("Ready for Hey Asher", "panelMessage")
        panel.addWidget(self.command_message)

        self.meter_label = _label("MIC LEVEL", "meterLabel")
        self.meter_label.setWordWrap(False)
        panel.addWidget(self.meter_label)
        meter_shell = QFrame()
        meter_shell.setObjectName("voiceMeterShell")
        meter_layout = QVBoxLayout(meter_shell)
        meter_layout.setContentsMargins(8, 4, 8, 4)
        self.waveform = VoiceMeter(meter_shell)
        meter_layout.addWidget(self.waveform)
        panel.addWidget(meter_shell)

        def stat_tile(title: str, value: str) -> tuple[QFrame, QLabel]:
            tile = QFrame()
            tile.setObjectName("statTile")
            layout = QVBoxLayout(tile)
            layout.setContentsMargins(11, 7, 11, 7)
            layout.setSpacing(3)
            layout.addWidget(_label(title, "statTitle"))
            value_label = _label(value, "statValue")
            layout.addWidget(value_label)
            return tile, value_label

        runtime_grid = QGridLayout()
        runtime_grid.setHorizontalSpacing(8)
        runtime_grid.setVerticalSpacing(8)

        brain_tile, self.brain_value = stat_tile("MODE", "Local only")
        session_tile, self.session_value = stat_tile("SESSION", "ACTIVE")
        mic_tile, self.mic_value = stat_tile("MIC", "STANDBY")
        voice_tile, self.voice_value = stat_tile("VOICE", "loading")

        runtime_grid.addWidget(brain_tile, 0, 0)
        runtime_grid.addWidget(session_tile, 0, 1)
        runtime_grid.addWidget(mic_tile, 1, 0)
        runtime_grid.addWidget(voice_tile, 1, 1)
        panel.addLayout(runtime_grid)
        panel.addStretch()

        quick_action = QHBoxLayout()
        quick_action.setSpacing(11)
        quick_copy = QVBoxLayout()
        quick_copy.setSpacing(2)
        self.quick_action_label = _label("START LISTENING", "quickActionTitle")
        self.quick_action_label.setWordWrap(False)
        quick_copy.addWidget(self.quick_action_label)
        self.quick_help = _label('Wake phrase: "Hey Asher"', "quickActionHelp")
        self.quick_help.setWordWrap(False)
        quick_copy.addWidget(self.quick_help)
        quick_action.addLayout(quick_copy, 1)
        self.quick_listen_button = self.listen_button
        panel.addLayout(quick_action)
        panel.addStretch()

        voice_panel.setMinimumWidth(264)
        voice_panel.setMaximumWidth(326)

        self._apply_hero_layout("wide")

        self.body.addWidget(hero, 7)

        # Real capabilities become a coherent glass shelf, not fake analytics.
        capability_shelf = QFrame()
        self.capability_shelf = capability_shelf
        capability_shelf.setObjectName("capabilityShelf")
        capability_layout = QVBoxLayout(capability_shelf)
        capability_layout.setContentsMargins(15, 13, 15, 15)
        capability_layout.setSpacing(10)

        capability_header = QHBoxLayout()
        capability_title = _label("CORE CAPABILITIES", "sectionKicker")
        capability_title.setWordWrap(False)
        capability_header.addWidget(capability_title)
        capability_header.addStretch()
        capability_meta = _label("LOCAL  |  GUARDED  |  OBSERVABLE", "sectionMeta")
        capability_meta.setWordWrap(False)
        capability_header.addWidget(capability_meta)
        capability_layout.addLayout(capability_header)

        capability_grid = QGridLayout()
        self.capability_grid = capability_grid
        capability_grid.setHorizontalSpacing(10)
        capability_grid.setVerticalSpacing(10)
        capabilities = (
            (
                "Memory + Context",
                "Local, editable and deletable context.",
                "memory",
                "#8ea5ad",
                "Memory",
            ),
            (
                "VoiceGuard",
                "Speaker identity and enrollment.",
                "voiceguard",
                "#5BBEFF",
                "Users & VoiceGuard",
            ),
            (
                "Permissions",
                "Controlled tools with explicit risk gates.",
                "permissions",
                "#8ea5ad",
                "Permissions",
            ),
            (
                "Activity",
                "An observable local audit trail.",
                "activity",
                "#8ea5ad",
                "Activity log",
            ),
        )
        self.capability_buttons: list[CapabilityCard] = []
        for title, description, icon_key, accent, page_name in capabilities:
            button = CapabilityCard(title, description, icon_key, accent)
            button.clicked.connect(
                lambda _checked=False, target=page_name: window.select_page(target)
            )
            self.capability_buttons.append(button)

        capability_layout.addLayout(capability_grid)
        self._apply_capability_layout("wide")
        self.body.addWidget(capability_shelf, 0)
        capability_shelf.hide()
        root_layout.addWidget(self.last_reply)

        composer = QFrame()
        self.composer = composer
        composer.setObjectName("composer")
        composer_layout = QHBoxLayout(composer)
        composer_layout.setContentsMargins(13, 8, 9, 8)
        composer_layout.setSpacing(8)

        composer_layout.addWidget(_label("↗", "composerArrow"))

        self.input = QLineEdit()
        self.input.setObjectName("heroInput")
        self.input.setPlaceholderText("Ask Asher or type a command…")
        self.input.returnPressed.connect(window.submit_text)
        composer_layout.addWidget(self.input, 1)

        enter_hint = _label("Enter ↵", "composerHint")
        enter_hint.setWordWrap(False)
        composer_layout.addWidget(enter_hint)

        send = QPushButton("Send")
        self.send_button = send
        send.setObjectName("sendButton")
        send.clicked.connect(window.submit_text)
        composer_layout.addWidget(send)
        root_layout.addWidget(composer)
        composer.setMinimumHeight(76)

        # Backward-compatible attributes used by older code/tests.
        self.offline = self.provider
        self.api = self.provider

        from asher.ui.conversation_home import install
        install(self)
        from asher.ui.web_chat_widget import install as install_web_chat
        install_web_chat(self)
        QTimer.singleShot(0, self._sync_layout_mode)

    def resizeEvent(self, event: Any) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_layout_mode()
        self._update_reply_preview()

    def _sync_layout_mode(self) -> None:
        if hasattr(self, 'chat_history'):
            from asher.ui.conversation_home import resize_columns
            resize_columns(self)
        viewport = getattr(self, "scroll", None)
        available_width = (
            viewport.viewport().width()
            if viewport is not None and viewport.viewport().width() > 0
            else self.width()
        )
        if available_width < 1030:
            mode = "compact"
        else:
            mode = "wide_dense" if self.height() < 720 else "wide"
        if mode == self._layout_mode:
            return
        self._layout_mode = mode
        self._apply_hero_layout(mode)
        self._apply_capability_layout(mode)
        self.voice_layout.invalidate()
        self.hero_layout.invalidate()
        self.capability_grid.invalidate()
        self.body.invalidate()
        self.voice_panel.updateGeometry()
        self.hero.updateGeometry()
        self.capability_shelf.updateGeometry()
        self.canvas.updateGeometry()

    def set_companion_view(self, enabled: bool) -> None:
        from asher.ui.conversation_home import select_view
        select_view(self, enabled)
        from asher.ui.web_chat_widget import sync
        sync(self)

    def refresh_chat(self, turns) -> None:
        from asher.ui.conversation_home import refresh_chat
        refresh_chat(self, turns)

    def _select_scene(self, character: bool) -> None:
        self.scene_stack.setCurrentIndex(1 if character else 0)
        self.orb_choice.setChecked(not character)
        self.update_companion_selector(self.companion_host.character)

    def _apply_hero_layout(self, mode: str) -> None:
        if not hasattr(self, "hero_layout"):
            return
        for widget in (self.intro_host, self.orb_frame, self.voice_panel):
            self.hero_layout.removeWidget(widget)
        self.voice_panel.hide()
        self.hero.setMinimumHeight(430)
        self.hero.setMaximumHeight(16777215)
        self.intro_host.setMinimumWidth(260)
        self.intro_host.setMaximumWidth(410)
        self.orb_frame.setMinimumWidth(290)
        self.hero_layout.setContentsMargins(40, 24, 16, 24)
        self.hero_layout.addWidget(self.intro_host, 0, 0)
        self.hero_layout.addWidget(self.orb_frame, 0, 1)
        self.hero_layout.setColumnStretch(0, 4)
        self.hero_layout.setColumnStretch(1, 6)
        self.hero_layout.setColumnStretch(2, 0)
        self.hero_layout.setRowStretch(0, 1)
        self.hero_layout.setRowStretch(1, 0)
        self.hero_layout.setRowMinimumHeight(0, 0)
        self.hero_layout.setRowMinimumHeight(1, 0)

    def _apply_capability_layout(self, mode: str) -> None:
        if not hasattr(self, "capability_grid"):
            return
        for button in self.capability_buttons:
            self.capability_grid.removeWidget(button)

        columns = 2 if mode == "compact" else 4
        for index, button in enumerate(self.capability_buttons):
            self.capability_grid.addWidget(
                button,
                index // columns,
                index % columns,
            )
        for column in range(4):
            self.capability_grid.setColumnStretch(
                column,
                1 if column < columns else 0,
            )

    def set_state_event(self, event: Any) -> None:
        state = getattr(event, "state", None)
        if isinstance(state, AssistantState):
            self.orb.set_state(state)
            state_text = state.value.upper().replace("_", " ")
            self.state.setText(state_text)
            self.command_state.setText(state_text)
            message = str(getattr(event, "message", "") or "").strip()
            if message:
                self.status.setText(message)
                self.command_message.setText(message)

    def sync_voice_mode(self, mode: str) -> None:
        if not hasattr(self, "dashboard_hands_free_mode"):
            return
        self.dashboard_hands_free_mode.setChecked(mode == "hands_free")
        self.dashboard_ptt_mode.setChecked(mode == "push_to_talk")
        for name in ("chat_hands_free_mode", "chat_ptt_mode"):
            button = getattr(self, name, None)
            if button is not None:
                button.setChecked((name == "chat_hands_free_mode") == (mode == "hands_free"))
        text = "Talk to Asher" if mode == "hands_free" else "Hold Space to Talk"
        if mode == "hands_free" and self.listen_button.text() == "Stop listening":
            text = "Stop listening"
        try:
            listening = self.controller.status().microphone_active
        except Exception:
            listening = False
        if self.window._voice_mode == "hands_free" and listening:
            text = "Stop listening"
        self.listen_button.setText(text)
        self.listen_button.setAccessibleName(text)
        self.listen_button.setToolTip("Start or stop hands-free listening" if mode == "hands_free" else "Hold Space or this button to talk")

    def refresh_status(self, status: Any) -> None:
        stopped = bool(status.emergency_stopped)
        self.listen_button.setEnabled(not stopped)
        self.quick_listen_button.setEnabled(not stopped)
        self.input.setEnabled(not stopped)
        self.send_button.setEnabled(not stopped)
        self.orb.set_state(status.state)
        self.studio_orb.set_state(status.state)
        microphone_level = (
            getattr(status, "microphone_level", 0.0)
            if status.microphone_active
            else 0.0
        )
        self.orb.set_audio_level(microphone_level)
        self.studio_orb.set_audio_level(microphone_level)
        self.waveform.set_active(bool(status.microphone_active))
        self.waveform.set_level(microphone_level)

        state_text = status.state.value.upper().replace("_", " ")
        message = status.message or visual_for_state(status.state).label
        self.state.setText(state_text)
        self.status.setText(message)
        self.command_state.setText(state_text)
        self.command_message.setText(message)

        listen_text = "Stop listening" if status.microphone_active else "Start listening"
        self.listen_button.setText("Stop listening" if status.microphone_active and self.window._voice_mode == "hands_free" else "Hold Space to Talk" if self.window._voice_mode == "push_to_talk" else "Talk to Asher")
        self.listen_button.setAccessibleName(self.listen_button.text())
        from asher.ui.conversation_home import refresh_voice
        refresh_voice(self, status)
        self.sync_voice_mode(self.window._voice_mode)
        self.quick_action_label.setText("VOICE MODE")

        mic_text = "active" if status.microphone_active else "standby"
        self.mic.setText(f"MIC | {mic_text}")
        self.mic_value.setText(mic_text.upper())

        if status.offline:
            self.provider.setText("MODE | local only")
            self.brain_value.setText("Local only")
        elif status.api_configured:
            self.provider.setText("MODE | local + API")
            self.brain_value.setText("Local + API")
        else:
            self.provider.setText("MODE | local")
            self.brain_value.setText("Local only")

        self.session_value.setText(
            "ACTIVE" if status.owner_session_active else "EXPIRED"
        )
        self.eyebrow.setText(
            (
                "SESSION ACTIVE"
                if status.owner_session_active
                else "SESSION EXPIRED"
            )
            + "  /  LOCAL-FIRST"
        )

    def update_companion_selector(self, appearance: str) -> None:
        is_female = (str(appearance).lower() == "female")
        if hasattr(self, "companion_male_btn"):
            self.companion_male_btn.setChecked(not is_female and self.scene_stack.currentIndex() == 1)
        if hasattr(self, "companion_female_btn"):
            self.companion_female_btn.setChecked(is_female and self.scene_stack.currentIndex() == 1)

    def refresh_settings(self, settings: DesktopSettings) -> None:
        self.studio_orb.set_low_resource_mode(settings.low_resource_mode)
        self.companion_host.set_low_resource_mode(settings.low_resource_mode)
        self.companion_male_btn.setEnabled(not settings.low_resource_mode)
        self.companion_female_btn.setEnabled(not settings.low_resource_mode)
        if settings.low_resource_mode:
            self._select_scene(False)
        profile = str(settings.voice_profile or "default").replace("_", " ")
        self.voice.setText(f"VOICE | {profile}")
        self.voice_value.setText(profile)
        comp = getattr(settings, "companion_appearance", "male")
        if hasattr(self, "companion_host"):
            self.companion_host.set_character(comp)
        self.update_companion_selector(comp)

    def show_reply(self, message: str) -> None:
        text = str(message or "").strip()
        self._last_reply_text = text
        self._update_reply_preview()
        self.last_reply.setToolTip(text)
        self.last_reply.setAccessibleDescription(text)
        self.last_reply.setVisible(False)
        if text:
            QTimer.singleShot(0, self._update_reply_preview)

    def _update_reply_preview(self) -> None:
        if not hasattr(self, "last_reply") or not self._last_reply_text:
            return
        available = max(180, self.last_reply.width() - 28)
        self.last_reply.setText(
            self.last_reply.fontMetrics().elidedText(
                self._last_reply_text,
                Qt.TextElideMode.ElideRight,
                available,
            )
        )
