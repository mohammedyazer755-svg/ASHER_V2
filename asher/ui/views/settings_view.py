"""ASHER settings view presentation and UI wiring."""
from __future__ import annotations
from PySide6.QtWidgets import (
    QTabWidget,
    QWidget,
    QVBoxLayout,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)
from asher.ui.controller import DesktopSettings, DiagnosticReport
from asher.ui.home_companion_widget import FemaleCompanion, MaleCompanion
from dataclasses import replace
from .base_page import scroll_area, _Page, _label
from .setup_wizard import SetupWizard, query_audio_devices

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class SettingsPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Settings", "Switch voice profiles at runtime and control local/API routing preferences.")
        self.window = window
        self._loaded_settings = None
        self.tabs = QTabWidget()
        self.tabs.setMaximumWidth(680)
        self.tabs.setAccessibleName('Settings sections')
        self.tabs.setAccessibleDescription('Choose a settings section. Use Left and Right Arrow to change tabs.')
        self.sections = {}
        self.section_layouts = {}
        for name in ('Voice', 'Models', 'Privacy', 'Appearance', 'Advanced'):
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(16, 16, 16, 16)
            layout.setSpacing(12)
            self.section_layouts[name] = layout
            self.sections[name] = scroll_area(content)
            self.tabs.addTab(self.sections[name], name)
        for index in range(self.tabs.count()):
            self.tabs.setTabToolTip(index, f'{self.tabs.tabText(index)} settings')
        if hasattr(window.controller, 'companion'):
            phone = QPushButton('Phone companion — status-only preview')
            phone.setAccessibleName('Local owner phone companion controls')
            def open_phone_controls():
                from asher.ui.phone_companion import show_phone_controls
                show_phone_controls(window.controller, self)
            phone.clicked.connect(open_phone_controls)
            self.section_layouts['Advanced'].addWidget(phone)
        tab_row = QHBoxLayout()
        tab_row.addWidget(self.tabs, 1)
        tab_row.addStretch()
        self.body.addLayout(tab_row, 1)
        voice_form = QFormLayout()
        self.voice = QComboBox()
        for name, label in window.controller.voice_profiles():
            self.voice.addItem(label, name)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 2.0)
        self.speed.setSingleStep(0.05)
        self.speed.setDecimals(2)
        self.style = QLineEdit()
        self.mic = QComboBox()
        self.mic.setAccessibleName('Microphone input device')
        self.mic.setAccessibleDescription('Choose an input device by its system device name. Automatic uses the Windows default input.')
        self.refresh_audio_devices()
        voice_form.addRow('Voice profile', self.voice)
        voice_form.addRow('Speed', self.speed)
        voice_form.addRow('Style', self.style)
        voice_form.addRow('Microphone input', self.mic)
        self.section_layouts['Voice'].addLayout(voice_form)
        setup = QPushButton('Audio and model setup wizard')
        setup.setAccessibleDescription('Test your microphone and speaker, check local model readiness, and try a first command.')
        setup.clicked.connect(self.open_setup_wizard)
        self.section_layouts['Voice'].addWidget(setup)

        config = getattr(getattr(window.controller, 'companion', None), 'config', None)
        model = getattr(config, 'ollama_model', 'Not configured by this controller')
        self.model_name = _label(f'Local conversation model: {model}', 'subtitle')
        self.section_layouts['Models'].addWidget(self.model_name)
        self.api = QCheckBox('Allow configured API provider')
        self.section_layouts['Models'].addWidget(self.api)
        self.section_layouts['Models'].addWidget(_label('Model installation and endpoints use the existing application configuration.', 'muted'))

        self.offline = QCheckBox('Offline-only mode (never use a network speech provider)')
        self.section_layouts['Privacy'].addWidget(self.offline)
        self.section_layouts['Privacy'].addWidget(_label('Inspect and remove saved information in Memory. Provider permissions remain enforced by the controller.', 'muted'))
        memory = QPushButton('Inspect local memory')
        memory.clicked.connect(lambda: window.select_page('Memory'))
        self.section_layouts['Privacy'].addWidget(memory)

        appearance_form = QFormLayout()
        self.companion_appearance = QComboBox()
        self.companion_appearance.addItem(MaleCompanion.label, 'male')
        self.companion_appearance.addItem(FemaleCompanion.label, 'female')
        appearance_form.addRow('Companion appearance', self.companion_appearance)
        self.low_resource = QCheckBox('Low-Resource / Minimal Mode')
        self.low_resource.setAccessibleName('Low-Resource / Minimal Mode')
        self.low_resource.setAccessibleDescription('Use a lightweight 2D Qt vector orb instead of Three.js WebGL. Camera gestures are disabled.')
        appearance_form.addRow('Rendering', self.low_resource)
        self.section_layouts['Appearance'].addLayout(appearance_form)
        self.section_layouts['Appearance'].addWidget(_label('Interface: Charcoal / Electric Sky Blue. Appearance follows the shared design tokens.', 'muted'))
        self.section_layouts['Advanced'].addWidget(_label('Ctrl+Shift+Space: emergency stop\nF11: companion fullscreen\nEsc: cancel current request and leave companion fullscreen', 'muted'))
        activity = QPushButton('Inspect activity and execution evidence')
        activity.clicked.connect(lambda: window.select_page('Activity'))
        self.section_layouts['Advanced'].addWidget(activity)
        for layout in self.section_layouts.values():
            layout.addStretch()

        self.diagnostics = DiagnosticsPage(window)
        self.sections['Diagnostics'] = self.diagnostics
        self.tabs.addTab(self.diagnostics, 'Diagnostics')
        safety = QWidget()
        safety_layout = QVBoxLayout(safety)
        safety_layout.setContentsMargins(16, 16, 16, 16)
        safety_layout.setSpacing(12)
        safety_layout.addWidget(_label('Safety and access', 'pageTitle'))
        safety_layout.addWidget(_label('Review action approvals, speaker enrollment, and capability permissions.', 'muted'))
        for label, route in [('Pending approvals and history', 'Confirmation'), ('Users and VoiceGuard', 'Users & VoiceGuard'), ('Capability permissions', 'Permissions')]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, route=route: window.select_page(route))
            safety_layout.addWidget(button)
        verify = QPushButton('Verify owner session')
        verify.clicked.connect(window.reauthenticate_owner)
        safety_layout.addWidget(verify)
        stop = QPushButton('Emergency stop')
        stop.setObjectName('dangerButton')
        stop.clicked.connect(window.emergency_stop)
        safety_layout.addWidget(stop)
        safety_layout.addStretch()
        self.sections['Safety'] = scroll_area(safety)
        self.sections['Safety'].setMaximumWidth(680)
        self.tabs.addTab(self.sections['Safety'], 'Safety')
        actions = QHBoxLayout()
        self.restore = QPushButton('Restore Defaults')
        self.restore.clicked.connect(self.restore_defaults)
        actions.addWidget(self.restore)
        actions.addStretch()
        self.save = QPushButton('Apply settings')
        self.save.setObjectName('primary')
        self.save.clicked.connect(window.apply_settings)
        actions.addWidget(self.save)
        actions_host = QWidget()
        actions_host.setMaximumWidth(680)
        actions_host.setLayout(actions)
        self.body.addWidget(actions_host)
        self.message = _label('Changes apply when you select Apply settings.', 'muted')
        self.body.addWidget(self.message)

    def select_section(self, name: str) -> None:
        if name in self.sections:
            self.tabs.setCurrentWidget(self.sections[name])

    def refresh_audio_devices(self) -> None:
        selected = self.mic.currentData() if hasattr(self, 'mic') else None
        self.mic.clear()
        self._audio_devices = query_audio_devices()
        for device in self._audio_devices:
            self.mic.addItem(device.label, device.index)
        index = self.mic.findData(selected)
        if index >= 0:
            self.mic.setCurrentIndex(index)

    def open_setup_wizard(self) -> None:
        wizard = SetupWizard(self.window, self.window)
        saved = self.mic.currentData()
        index = wizard.device.findData(saved)
        if index >= 0:
            wizard.device.setCurrentIndex(index)
        wizard.exec()
        selected = wizard.device.currentData()
        index = self.mic.findData(selected)
        if index >= 0:
            self.mic.setCurrentIndex(index)

    def restore_defaults(self) -> None:
        defaults = DesktopSettings()
        names = [self.voice.itemData(i) for i in range(self.voice.count())]
        if defaults.voice_profile not in names:
            defaults = replace(defaults, voice_profile='offline_male' if 'offline_male' in names else names[0] if names else defaults.voice_profile)
        loaded = self._loaded_settings
        self.load(defaults, force=True)
        self._loaded_settings = loaded
        self.message.setText('Defaults restored in this form. Select Apply settings to save them.')

    def load(self, settings: DesktopSettings, *, force: bool = False) -> None:
        if not force and settings == self._loaded_settings:
            return
        self._loaded_settings = settings
        index = self.voice.findData(settings.voice_profile)
        if index >= 0:
            self.voice.setCurrentIndex(index)
        comp_app = getattr(settings, "companion_appearance", "male")
        comp_idx = self.companion_appearance.findData(comp_app)
        if comp_idx >= 0:
            self.companion_appearance.setCurrentIndex(comp_idx)
        self.low_resource.setChecked(settings.low_resource_mode)
        self.speed.setValue(settings.speech_speed)
        self.style.setText(settings.speech_style)
        self.offline.setChecked(settings.offline_only)
        self.api.setChecked(settings.api_enabled)
        selected = self.mic.findData(settings.microphone_index)
        if selected < 0 and settings.microphone_index is not None:
            self.mic.addItem(f'Saved audio device · {settings.microphone_index}', settings.microphone_index)
            selected = self.mic.count() - 1
        self.mic.setCurrentIndex(max(0, selected))


class DiagnosticsPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Diagnostics", "Check microphone, transcription, speech, UI, and API readiness without exposing credentials.")
        self.window = window
        card, layout = self.add_card()
        self.summary = _label("Diagnostics have not run yet.", "state")
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Check", "Status"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        run = QPushButton("Run diagnostics")
        run.setObjectName("primary")
        run.clicked.connect(window.run_diagnostics)
        layout.addWidget(run)

    def refresh(self, report: DiagnosticReport) -> None:
        self.summary.setText(report.summary)
        self.table.setRowCount(0)
        for name, status in report.checks.items():
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(name))
            self.table.setItem(row, 1, QTableWidgetItem(status))


class SettingsActions:
    """Controller-backed UI operations retained on the main window interface."""

    def apply_settings(self) -> None:
        profile = self.settings_page.voice.currentData()
        mic = self.settings_page.mic.currentData()
        companion = self.settings_page.companion_appearance.currentData()
        changes = {
            "voice_profile": profile,
            "speech_speed": self.settings_page.speed.value(),
            "speech_style": self.settings_page.style.text().strip(),
            "offline_only": self.settings_page.offline.isChecked(),
            "api_enabled": self.settings_page.api.isChecked(),
            "microphone_index": None if mic is None else int(mic),
            "companion_appearance": companion,
            "low_resource_mode": self.settings_page.low_resource.isChecked(),
        }
        if hasattr(self.home, "companion_host"):
            self.home.companion_host.set_character(companion)
        self._run(self.controller.update_settings, on_result=self._settings_result, **changes)

    def _settings_result(self, settings: DesktopSettings) -> None:
        self.settings_page.message.setText(f"Applied {settings.voice_profile}; future speech uses the new profile.")
        self._refresh_views()

    def run_diagnostics(self) -> None:
        self._run(self.controller.run_diagnostics, on_result=self._diagnostics_result)

    def _diagnostics_result(self, report: DiagnosticReport) -> None:
        self.diagnostics_page.refresh(report)
        self.settings_page.diagnostics.refresh(report)
