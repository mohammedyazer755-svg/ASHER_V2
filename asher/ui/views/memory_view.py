"""ASHER memory view presentation and UI wiring."""
from __future__ import annotations
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
    QLineEdit,
)
from asher.ui.controller import MemoryRecord
from typing import Any
from .base_page import _Page

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class MemoryPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Memory manager", "Inspect, edit, or remove local memories. Sensitive values stay behind the controller boundary.")
        self.window = window
        card, layout = self.add_card()
        self._records = ()
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search local memories')
        self.search.setAccessibleName('Search local memories')
        self.search.textChanged.connect(lambda _: self.refresh(self._records))
        layout.addWidget(self.search)
        self.table = QTableWidget(0, 7)
        self.table.setObjectName("memoryTable")
        self.table.setHorizontalHeaderLabels(["Key", "Value", "Type", "Sensitivity", "Source", "Confidence", "Updated"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.DoubleClicked | QTableWidget.EditTrigger.EditKeyPressed | QTableWidget.EditTrigger.SelectedClicked)
        self.table.setAccessibleName("Stored memory keys and content")
        self.table.setAccessibleDescription("All authorized stored keys. Arrow keys navigate rows. F2 or double-click a visible value to edit; Return commits; Escape discards an edit. Protected values cannot be edited until revealed.")
        self.table.itemChanged.connect(self._edit_inline)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        self.reveal_sensitive = QCheckBox("Reveal sensitive values in this local view")
        self.reveal_sensitive.stateChanged.connect(lambda _state: self.refresh(self.window.controller.list_memories()))
        layout.addWidget(self.reveal_sensitive)
        row = QHBoxLayout()
        add = QPushButton("Add memory")
        add.setObjectName("primary")
        add.clicked.connect(window.add_memory)
        edit = QPushButton("Edit selected")
        edit.clicked.connect(window.edit_memory)
        delete = QPushButton("Delete selected")
        delete.setObjectName("dangerButton")
        delete.clicked.connect(window.delete_memory)
        self.export_button = QPushButton("Export JSON")
        self.export_button.clicked.connect(window.export_memories)
        row.addWidget(add)
        row.addWidget(edit)
        row.addWidget(delete)
        row.addWidget(self.export_button)
        self.wipe_button = QPushButton('Wipe all memories')
        self.wipe_button.setObjectName('dangerButton')
        self.wipe_button.clicked.connect(window.wipe_memories)
        row.addWidget(self.wipe_button)
        row.addStretch()
        layout.addLayout(row)

        from .personal_panel import PersonalLearningPanel
        _,personal_layout=self.add_card('Personal profile and learning')
        self.personal_panel=PersonalLearningPanel(window,self)
        personal_layout.addWidget(self.personal_panel)

    def refresh(self, records: tuple[MemoryRecord, ...]) -> None:
        self.personal_panel.refresh()
        self._records = tuple(records)
        blocker = QSignalBlocker(self.table)
        selected = self.selected_id()
        query = self.search.text().strip().casefold()
        self.table.setRowCount(0)
        for record in self._records:
            value = record.value if self.reveal_sensitive.isChecked() or record.sensitivity != 'sensitive' else '[protected]'
            if query and query not in ' '.join((record.key, value, record.memory_type, record.sensitivity)).casefold():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = (
                record.key,
                record.value if self.reveal_sensitive.isChecked() or record.sensitivity != "sensitive" else "[protected]",
                record.memory_type,
                record.sensitivity,
                record.source,
                f"{record.confidence:.0%}",
                record.updated_at.strftime("%Y-%m-%d %H:%M"),
            )
            item = QTableWidgetItem(record.memory_id)
            item.setData(Qt.ItemDataRole.UserRole, record.memory_id)
            self.table.setVerticalHeaderItem(row, item)
            for col, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if col != 1 or (record.sensitivity == "sensitive" and not self.reveal_sensitive.isChecked()):
                    cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, col, cell)
            if record.memory_id == selected:
                self.table.selectRow(row)

    def _edit_inline(self, item):
        if item.column() != 1:
            return
        header = self.table.verticalHeaderItem(item.row())
        identity = header.data(Qt.ItemDataRole.UserRole) if header else None
        record = next((r for r in self._records if r.memory_id == identity), None)
        if record is None or item.text() == record.value:
            return
        if record.sensitivity == 'sensitive' and not self.reveal_sensitive.isChecked():
            self.refresh(self._records)
            return
        value = item.text()
        answer = QMessageBox.question(self, 'Save memory edit',
            f'Save edited local memory?\nKey: {record.key}\nMemory ID: {record.memory_id}\nType: {record.memory_type}\nSensitivity: {record.sensitivity}\nRisk: local content replacement.\nThe existing value will be replaced.',
            defaultButton=QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            self.refresh(self._records)
            return
        self.table.setEnabled(False)
        def save():
            current = next((r for r in self.window.controller.list_memories() if r.memory_id == identity), None)
            if current is None or current.updated_at != record.updated_at:
                raise RuntimeError('Memory changed during editing. Refresh before saving again.')
            return self.window.controller.update_memory(identity, value, record.memory_type, record.sensitivity,
                                                        record.sensitivity == 'sensitive')
        def settled():
            self.table.setEnabled(True)
            self.window._refresh_views()
        self.window._run(save, on_finished=settled)

    def selected_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        header = self.table.verticalHeaderItem(row)
        return header.data(Qt.ItemDataRole.UserRole) if header else None


class MemoryActions:
    """Controller-backed UI operations retained on the main window interface."""

    @staticmethod
    def _memory_dialog(parent: QWidget, current: MemoryRecord | None = None) -> tuple[str, str, str, str, bool] | None:
        key, ok = QInputDialog.getText(parent, "Memory key", "Key:", text=current.key if current else "")
        if not ok:
            return None
        value, ok = QInputDialog.getText(parent, "Memory value", "Value:", text=current.value if current else "")
        if not ok:
            return None
        types = ["semantic", "preference", "relationship", "goal", "task"]
        type_index = types.index(current.memory_type) if current and current.memory_type in types else 0
        memory_type, ok = QInputDialog.getItem(parent, "Memory type", "Type:", types, current=type_index, editable=False)
        if not ok:
            return None
        sensitivities = ["public", "private", "sensitive"]
        sensitivity_index = sensitivities.index(current.sensitivity) if current and current.sensitivity in sensitivities else 1
        sensitivity, ok = QInputDialog.getItem(parent, "Sensitivity", "Sensitivity:", sensitivities, current=sensitivity_index, editable=False)
        consented = False
        if ok and sensitivity == "sensitive":
            consented = QMessageBox.question(
                parent,
                "Sensitive memory consent",
                "Store this value as sensitive local memory? You can delete it later.",
            ) == QMessageBox.StandardButton.Yes
            if not consented:
                return None
        return (key, value, memory_type, sensitivity, consented) if ok else None

    def add_memory(self) -> None:
        values = self._memory_dialog(self)
        if values is not None:
            self._run(self.controller.create_memory, *values, on_result=lambda _result: self._refresh_views())

    def edit_memory(self) -> None:
        memory_id = self.memory_page.selected_id()
        if not memory_id:
            self._show_error("Select a memory first")
            return
        current = next((item for item in self.controller.list_memories() if item.memory_id == memory_id), None)
        values = self._memory_dialog(self, current)
        if values is not None:
            _key, value, memory_type, sensitivity, consented = values
            self._run(self.controller.update_memory, memory_id, value, memory_type, sensitivity, consented, on_result=lambda _result: self._refresh_views())

    def delete_memory(self) -> None:
        memory_id = self.memory_page.selected_id()
        if not memory_id:
            self._show_error("Select a memory first")
            return
        answer = QMessageBox.question(self, "Delete memory", "Delete the selected memory? This cannot be undone.")
        if answer == QMessageBox.StandardButton.Yes:
            self._run(self.controller.delete_memory, memory_id, on_result=lambda _result: self._refresh_views())

    def export_memories(self) -> None:
        destination, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export local memories",
            "asher-memories.json",
            "JSON files (*.json)",
        )
        destination = destination.strip()
        if not destination:
            return
        if not destination.casefold().endswith(".json"):
            destination += ".json"
        self._run(
            self.controller.export_memories,
            destination,
            on_result=self._memory_export_result,
        )

    def _memory_export_result(self, _destination: Any) -> None:
        self.header_message.setText(
            "Memory export completed to the selected local JSON file."
        )
        self._refresh_views()


    def wipe_memories(self) -> None:
        """Delete a confirmed snapshot through existing controller permissions."""
        ids = tuple(record.memory_id for record in self.controller.list_memories())
        if not ids or not self.memory_page.wipe_button.isEnabled():
            return
        answer = QMessageBox.question(self, 'Wipe local memory', f'Delete all {len(ids)} local memories? This cannot be undone.', defaultButton=QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        def delete_batch():
            for memory_id in ids:
                self.controller.delete_memory(memory_id)
        self._memory_wipe_failure = ''
        self.memory_page.wipe_button.setEnabled(False)
        self._run(delete_batch, on_error=self._memory_wipe_error, on_finished=self._memory_wipe_finished)

    def _memory_wipe_error(self, message: str) -> None:
        self._memory_wipe_failure = message

    def _memory_wipe_finished(self) -> None:
        self.memory_page.wipe_button.setEnabled(True)
        self._refresh_views()
        if self._memory_wipe_failure:
            self._show_error(f'Memory wipe stopped; some memories may remain. {self._memory_wipe_failure}')
