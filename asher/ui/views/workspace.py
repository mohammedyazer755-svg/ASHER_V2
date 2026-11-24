"""ASHER workspace presentation and UI wiring."""
from __future__ import annotations
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout
from typing import Any
from .activity_view import ActivityPage, ConversationPage
from .tasks_view import TasksPage
from .approvals_view import ConfirmationPage
from .base_page import _label
from .companion_view import CompanionModePage
from .home_view import HomePage
from .memory_view import MemoryPage
from .safety_view import PermissionsPage, UsersPage
from .settings_view import DiagnosticsPage, SettingsPage
from .widgets import AmbientWorkspace, BrandMark, StatusChipLabel, VectorNavButton

NAV_ITEMS = (("Conversation", "conversation"), ("Tasks", "activity"), ("Activity", "activity"), ("Memory", "memory"), ("Settings", "settings"))


class WorkspaceMixin:
    """Build the workspace shell and maintain its responsive navigation."""

    def _build_shell(self) -> None:
        self.mode_stack = QStackedWidget()
        self.setCentralWidget(self.mode_stack)

        workspace = AmbientWorkspace()
        self.workspace = workspace
        workspace.setObjectName("workspace")
        root = QVBoxLayout(workspace)
        self.workspace_root_layout = root
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        shell = QFrame()
        self.workspace_shell = shell
        shell.setObjectName("workspaceShell")
        shell_layout = QHBoxLayout(shell)
        self.workspace_shell_layout = shell_layout
        shell_layout.setContentsMargins(14, 14, 14, 14)
        shell_layout.setSpacing(12)
        root.addWidget(shell, 1)

        sidebar = QFrame()
        self.sidebar = sidebar
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(190)
        side = QVBoxLayout(sidebar)
        self.sidebar_layout = side
        side.setContentsMargins(14, 19, 14, 16)
        side.setSpacing(4)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(6)
        brand_mark = BrandMark()
        brand_row.addWidget(brand_mark)
        brand_copy = QVBoxLayout()
        brand_copy.setSpacing(1)
        self.brand_label = _label("ASHER", "brand")
        self.brand_label.setWordWrap(False)
        self.brand_subtitle = _label("COMPANION", "brandSub")
        self.brand_subtitle.setWordWrap(False)
        brand_copy.addWidget(self.brand_label)
        brand_copy.addWidget(self.brand_subtitle)
        brand_row.addLayout(brand_copy, 1)
        self.sidebar_toggle = QPushButton("‹")
        self.sidebar_toggle.setObjectName("sidebarToggle")
        self.sidebar_toggle.setFixedSize(28, 28)
        self.sidebar_toggle.setToolTip("Collapse navigation sidebar")
        self.sidebar_toggle.setAccessibleName("Collapse navigation sidebar")
        self.sidebar_toggle.clicked.connect(self.toggle_sidebar)
        brand_row.addWidget(self.sidebar_toggle)
        side.addLayout(brand_row)
        side.addSpacing(16)
        self.nav_section_labels = [_label("WORKSPACE", "sectionHeader")]
        side.addWidget(self.nav_section_labels[0])
        for name, icon_key in NAV_ITEMS:
            display_name = "VoiceGuard" if name == "Users & VoiceGuard" else name.replace(" & ", " + ")
            button = VectorNavButton(display_name, icon_key)
            button.setToolTip(name)
            button.setAccessibleName(f"{name} navigation")
            button.setAccessibleDescription(f"Show the {name} page")
            route = "Home" if name == "Conversation" else "Activity log" if name == "Activity" else name
            button.clicked.connect(lambda _checked=False, item=route: self.select_page(item))
            self._nav_buttons.append(button)
            if name == 'Settings':
                side.addStretch()
                utility = _label('UTILITY', 'sectionHeader')
                self.nav_section_labels.append(utility)
                side.addWidget(utility)
            side.addWidget(button)
        core = QFrame()
        self.sidebar_core = core
        core.setObjectName("sidebarCore")
        core_layout = QVBoxLayout(core)
        core_layout.setContentsMargins(11, 10, 11, 10)
        core_layout.setSpacing(4)
        core_layout.addWidget(_label("LOCAL CORE", "sidebarCoreTitle"))
        core_layout.addWidget(_label("Memory stays local", "sidebarCoreText"))
        core_layout.addWidget(_label("Guarded actions · auditable steps", "sidebarCoreText"))
        side.addWidget(core)
        shell_layout.addWidget(sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(12)
        header = QFrame()
        self.header = header
        header.setObjectName("header")
        header.setMinimumHeight(70)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(17, 8, 12, 8)
        header_layout.setSpacing(9)

        state_dot = QFrame()
        self.header_state_dot = state_dot
        state_dot.setObjectName("stateDot")
        state_dot.setFixedSize(8, 8)
        state_dot.setAccessibleName("Assistant status indicator")
        header_layout.addWidget(state_dot)
        self.header_state = _label("STANDBY", "state")
        self.header_state.setWordWrap(False)
        header_layout.addWidget(self.header_state)
        self.header_message = _label("Ready for Hey Asher", "muted")
        self.header_message.setWordWrap(False)
        header_layout.addWidget(self.header_message, 1)
        header_layout.addStretch(1)

        trust_cluster = QFrame()
        trust_cluster.setObjectName("trustCluster")
        trust_layout = QHBoxLayout(trust_cluster)
        trust_layout.setContentsMargins(5, 4, 5, 4)
        trust_layout.setSpacing(2)
        self.privacy_badge = _label("Provider status", "privacyBadge")
        self.privacy_badge.setAccessibleName("Processing privacy status")
        self.privacy_badge.setWordWrap(False)
        trust_layout.addWidget(self.privacy_badge)
        self.header_offline = StatusChipLabel("LOCAL ONLY", "#00e5ff")
        trust_layout.addWidget(self.header_offline)
        self.header_api = StatusChipLabel("API DISABLED", "#5c6a82")
        trust_layout.addWidget(self.header_api)
        self.header_session = StatusChipLabel("SESSION ACTIVE", "#00ff88")
        trust_layout.addWidget(self.header_session)
        header_layout.addWidget(trust_cluster)
        self.reauthenticate_button = QPushButton("Re-authenticate")
        self.reauthenticate_button.setObjectName("reauthButton")
        self.reauthenticate_button.setToolTip(
            "Use device authentication to create a fresh owner session"
        )
        self.reauthenticate_button.clicked.connect(self.reauthenticate_owner)
        self.reauthenticate_button.setVisible(False)
        header_layout.addWidget(self.reauthenticate_button)
        cmd_center = QPushButton("COMMAND CENTER")
        cmd_center.setObjectName("commandCenterButton")
        cmd_center.setToolTip("Switch to Fullscreen Holographic Command Center (F11)")
        cmd_center.setMinimumHeight(32)
        cmd_center.setStyleSheet(
            "QPushButton#commandCenterButton {"
            "  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 229, 255, 0.16), stop:1 rgba(0, 160, 230, 0.28));"
            "  color: #00e5ff;"
            "  font-weight: 700;"
            "  font-size: 11px;"
            "  letter-spacing: 0.08em;"
            "  border: 1px solid #00e5ff;"
            "  border-radius: 6px;"
            "  padding: 4px 14px;"
            "}"
            "QPushButton#commandCenterButton:hover {"
            "  background: #00e5ff;"
            "  color: #02050b;"
            "  font-weight: 800;"
            "}"
        )
        cmd_center.clicked.connect(lambda: self._set_companion_mode(True, manual=True))
        self.command_center_button = cmd_center
        header_layout.addWidget(cmd_center)
        stop = QPushButton("Emergency stop")
        stop.setObjectName("dangerButton")
        stop.setMinimumHeight(32)
        stop.setMaximumWidth(125)
        stop.clicked.connect(self.emergency_stop)
        self.emergency_stop_button = stop
        header_layout.addWidget(stop)
        reset_stop = QPushButton("Reset stop")
        reset_stop.clicked.connect(self.reset_emergency_stop)
        reset_stop.setVisible(False)
        self.reset_stop_button = reset_stop
        header_layout.addWidget(reset_stop)
        right.addWidget(header)

        self.stack = QStackedWidget()
        self.home = HomePage(self)
        self.conversation_page = ConversationPage(self)
        self.confirmation_page = ConfirmationPage(self)
        self.memory_page = MemoryPage(self)
        self.users_page = UsersPage(self)
        self.permissions_page = PermissionsPage(self)
        self.activity_page = ActivityPage(self)
        self.tasks_page = TasksPage(self)
        self.settings_page = SettingsPage(self)
        self.diagnostics_page = DiagnosticsPage(self)
        pages = (
            ("Home", self.home),
            ("Conversation", self.conversation_page),
            ("Confirmation", self.confirmation_page),
            ("Memory", self.memory_page),
            ("Users & VoiceGuard", self.users_page),
            ("Permissions", self.permissions_page),
            ("Activity log", self.activity_page),
            ("Tasks", self.tasks_page),
            ("Settings", self.settings_page),
            ("Diagnostics", self.diagnostics_page),
        )
        for name, page in pages:
            self._pages[name] = page
            self.stack.addWidget(page)
        right.addWidget(self.stack, 1)
        shell_layout.addLayout(right, 1)

        self.companion_mode = CompanionModePage(self)
        self.mode_stack.addWidget(workspace)
        self.mode_stack.addWidget(self.companion_mode)
        self.mode_stack.setCurrentWidget(workspace)
        self.companion_mode.refresh_settings(self.controller.settings())
        # Warm the sealed local WebGL surface while Workspace is visible.
        # Mode switching itself still follows controller truth immediately.
        self.companion_mode.orb.prewarm()
        self.select_page("Home")

    def resizeEvent(self, event: Any) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "workspace"):
            self._sync_workspace_density()

    def toggle_sidebar(self) -> None:
        self.set_sidebar_collapsed(not self._sidebar_collapsed)

    def set_sidebar_collapsed(self, collapsed: bool, *, persist: bool = True) -> None:
        self._sidebar_collapsed = bool(collapsed)
        if persist:
            setter = getattr(self.controller, "set_ui_preference", None)
            if callable(setter):
                try:
                    setter("sidebar_collapsed", self._sidebar_collapsed)
                except Exception:
                    pass
        self._sync_workspace_density()

    def _sync_workspace_density(self) -> None:
        """Apply a user-selected sidebar width and responsive outer spacing."""

        if not hasattr(self, "sidebar"):
            return
        compact = bool(self._sidebar_collapsed)
        constrained = self.width() < 1300 or self.height() < 800
        self._compact_shell = constrained
        edge = 12 if constrained else 20
        self.workspace_root_layout.setContentsMargins(0, 0, 0, 0)
        self.workspace_shell_layout.setContentsMargins(12 if constrained else 14, 12 if constrained else 14, edge, edge)
        self.workspace_shell_layout.setSpacing(10 if constrained else 12)
        self.sidebar.setFixedWidth(78 if compact else 190)
        self.sidebar_layout.setContentsMargins(10 if compact else 14, 17 if compact else 19, 10 if compact else 14, 14 if compact else 16)

        self.brand_label.setVisible(not compact)
        self.brand_subtitle.setVisible(not compact)
        self.sidebar_toggle.setText("›" if compact else "‹")
        self.sidebar_toggle.setToolTip("Expand navigation sidebar" if compact else "Collapse navigation sidebar")
        self.sidebar_toggle.setAccessibleName(self.sidebar_toggle.toolTip())
        for label in self.nav_section_labels:
            label.setVisible(not compact)
        self.sidebar_core.hide()
        self.header_message.setVisible(not constrained or self.header_state.text() == "ERROR")
        for button, (name, _icon_key) in zip(self._nav_buttons, NAV_ITEMS):
            button.setText("" if compact else ("VoiceGuard" if name == "Users & VoiceGuard" else name.replace(" & ", " + ")))
            button.setToolTip(name)
        QTimer.singleShot(0, self.home._sync_layout_mode)
        from asher.ui.web_chat_widget import sync
        sync(self.home)
