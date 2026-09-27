"""ASHER approvals view presentation and UI wiring."""
from __future__ import annotations
from asher.core.redaction import redact_mapping, redact_text
import json
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
)
from asher.ui.controller import AuditRecord, PendingAction
from .base_page import _Page, _label

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class ConfirmationPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Pending confirmation", "Review the exact target and effect before approving a consequential action.")
        self.window = window
        card, layout = self.add_card()
        form = QFormLayout()
        self.action = _label("—")
        self.target = _label("—")
        self.effect = _label("—")
        self.risk = _label("—")
        self.expires = _label("—")
        form.addRow("Action", self.action)
        form.addRow("Target", self.target)
        form.addRow("Effect", self.effect)
        form.addRow("Risk", self.risk)
        form.addRow("Expires", self.expires)
        layout.addLayout(form)
        layout.addWidget(_label("Preview", "subtitle"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName('Action effect preview')
        self.preview.setAccessibleDescription('Read the proposed changes before approving or rejecting this action.')
        self.preview.setMinimumHeight(150)
        layout.addWidget(self.preview)
        layout.addWidget(_label("Exact tool arguments (including target paths)", "subtitle"))
        self.arguments = QPlainTextEdit()
        self.arguments.setReadOnly(True)
        self.arguments.setAccessibleName("Exact action arguments")
        self.arguments.setAccessibleDescription("Read the complete arguments and file paths before approving. Approval is bound to this payload and authenticated session.")
        layout.addWidget(self.arguments)
        row = QHBoxLayout()
        self.approve = QPushButton("Approve in local UI")
        self.approve.setObjectName("primary")
        self.approve.clicked.connect(window.approve_pending)
        self.reject = QPushButton("Reject")
        self.reject.clicked.connect(window.reject_pending)
        row.addWidget(self.approve)
        row.addWidget(self.reject)
        row.addStretch()
        layout.addLayout(row)
        self.empty = _label("There is no action waiting for approval.", "muted")
        layout.addWidget(self.empty)
        _, history = self.add_card('Approval history')
        self.history = QTableWidget(0, 4)
        self.history.setHorizontalHeaderLabels(['Time', 'Event', 'Result', 'Details'])
        self.history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        history.addWidget(self.history)

    def refresh(self, pending: PendingAction | None) -> None:
        active = pending is not None
        self.approve.setEnabled(active)
        self.reject.setEnabled(active)
        self.empty.setVisible(not active)
        if not active:
            for label in (self.action, self.target, self.effect, self.risk, self.expires):
                label.setText("—")
            self.preview.clear()
            self.arguments.clear()
            return
        self.action.setText(redact_text(pending.action))
        self.target.setText(redact_text(pending.target))
        self.effect.setText(redact_text(pending.effect))
        self.risk.setText(pending.risk.name.replace("_", " "))
        self.expires.setText(pending.expires_at.strftime("%H:%M:%S UTC"))
        self.preview.setPlainText(json.dumps(redact_mapping(pending.preview), indent=2, ensure_ascii=False))
        self.arguments.setPlainText(json.dumps(redact_mapping(pending.arguments or pending.preview), indent=2, ensure_ascii=False))


    def refresh_history(self, records: tuple[AuditRecord, ...]) -> None:
        """Show controller audit evidence; never infer an approval outcome."""
        records = tuple(r for r in records if 'confirm' in r.event.casefold() or 'approv' in r.event.casefold())
        self.history.setRowCount(len(records))
        for row, record in enumerate(records):
            for column, value in enumerate((record.timestamp.strftime('%Y-%m-%d %H:%M:%S'), record.event, record.result, json.dumps(dict(record.details), ensure_ascii=False))):
                self.history.setItem(row, column, QTableWidgetItem(value))
