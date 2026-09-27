"""ASHER safety view presentation and UI wiring."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)
from asher.ui.controller import PermissionRecord, UserRecord
from .base_page import _Page, _label

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class UsersPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Users & VoiceGuard", "Manage roles and enrollment state. Recording/training stays delegated to the VoiceGuard adapter.")
        self.window = window
        card, layout = self.add_card("Authorized speakers")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "Role", "Enrollment", "Samples", "ID"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        enroll = QPushButton("Enroll user")
        enroll.setObjectName("primary")
        enroll.clicked.connect(window.enroll_user)
        sample = QPushButton("Capture sample")
        sample.clicked.connect(window.capture_sample)
        train = QPushButton("Train VoiceGuard")
        train.clicked.connect(window.train_voiceguard)
        revoke = QPushButton("Revoke selected")
        revoke.setObjectName("dangerButton")
        revoke.clicked.connect(window.revoke_user)
        for button in (enroll, sample, train, revoke):
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self.note = _label("No classifier result is shown until a real adapter supplies one.", "warning")
        layout.addWidget(self.note)

    def refresh(self, records: tuple[UserRecord, ...]) -> None:
        self.table.setRowCount(0)
        for record in records:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col, value in enumerate((record.display_name, record.role, record.enrollment_status, record.samples, record.user_id)):
                item = QTableWidgetItem(str(value))
                if col == 4:
                    item.setData(Qt.ItemDataRole.UserRole, record.user_id)
                self.table.setItem(row, col, item)

    def selected_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 4)
        return item.data(Qt.ItemDataRole.UserRole) if item else None


class PermissionsPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Permission controls", "Risk labels are visible beside every capability; guest permissions are constrained by the controller.")
        self.window = window
        card, layout = self.add_card()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Role", "Capability", "Risk", "Allowed"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(window.permission_changed)
        layout.addWidget(self.table)
        self._updating = False

    def refresh(self, records: tuple[PermissionRecord, ...]) -> None:
        self._updating = True
        try:
            self.table.setRowCount(0)
            for record in records:
                row = self.table.rowCount()
                self.table.insertRow(row)
                for col, value in enumerate((record.role, record.capability, record.risk.name.replace("_", " "))):
                    self.table.setItem(row, col, QTableWidgetItem(str(value)))
                allowed = QTableWidgetItem()
                allowed.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                allowed.setCheckState(Qt.CheckState.Checked if record.allowed else Qt.CheckState.Unchecked)
                allowed.setData(
                    Qt.ItemDataRole.UserRole,
                    (record.role, record.capability, record.actor_id),
                )
                self.table.setItem(row, 3, allowed)
        finally:
            self._updating = False


class SafetyActions:
    """Controller-backed UI operations retained on the main window interface."""

    def enroll_user(self) -> None:
        name, ok = QInputDialog.getText(self, "Enroll user", "Display name:")
        if not ok or not name.strip():
            return
        role, ok = QInputDialog.getItem(self, "Enroll user", "Role:", ["owner", "trusted", "guest"], 1, False)
        if ok:
            self._run(self.controller.enroll_user, name, role, on_result=lambda _result: self._refresh_views())

    def capture_sample(self) -> None:
        user_id = self.users_page.selected_id()
        if user_id:
            selected = next((item for item in self.controller.list_users() if item.user_id == user_id), None)
            if selected is not None and selected.enrollment_status == "awaiting_recording_consent":
                answer = QMessageBox.question(
                    self,
                    "Voice recording consent",
                    "Record and retain this user's voice sample in the private VoiceGuard directory? "
                    "You can revoke enrollment later.",
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
                confirm = getattr(self.controller, "confirm_voice_recording_consent", None)
                if not callable(confirm):
                    self._show_error("This controller has no consented VoiceGuard recorder")
                    return
                self._run(
                    confirm,
                    user_id,
                    on_result=lambda _result: self._run(
                        self.controller.capture_voice_sample,
                        user_id,
                        on_result=lambda _captured: self._refresh_views(),
                    ),
                )
            else:
                self._run(self.controller.capture_voice_sample, user_id, on_result=lambda _result: self._refresh_views())
        else:
            self._show_error("Select a user first")

    def train_voiceguard(self) -> None:
        user_id = self.users_page.selected_id()
        if user_id:
            self._run(self.controller.train_voiceguard, user_id, on_result=lambda _result: self._refresh_views())
        else:
            self._show_error("Select a user first")

    def revoke_user(self) -> None:
        user_id = self.users_page.selected_id()
        if user_id and QMessageBox.question(self, "Revoke user", "Revoke this user and their enrollment?") == QMessageBox.StandardButton.Yes:
            self._run(self.controller.revoke_user, user_id, on_result=lambda _result: self._refresh_views())

    def permission_changed(self, item: QTableWidgetItem) -> None:
        if self.permissions_page._updating or item.column() != 3:
            return
        values = item.data(Qt.ItemDataRole.UserRole)
        if not values:
            return
        role, capability, actor_id = (*values, "") if len(values) == 2 else values
        allowed = item.checkState() == Qt.CheckState.Checked
        self._run(
            self.controller.set_permission,
            role,
            capability,
            allowed,
            actor_id=actor_id or None,
            on_result=lambda _result: self._refresh_views(),
        )
