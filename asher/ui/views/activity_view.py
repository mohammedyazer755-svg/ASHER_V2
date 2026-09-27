"""ASHER activity view presentation and UI wiring."""
from __future__ import annotations
import html
import json
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)
from asher.ui.controller import AuditRecord, ConversationTurn, LiveStep
from asher.ui.conversation_home import format_message_html, format_tool_outcome_html
from asher.ui.theme_tokens import PALETTE, TYPE_SIZES, RADII
from .base_page import format_header, _Page

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from asher.ui.window import AsherMainWindow


class _RichTimelineBrowser(QTextBrowser):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setOpenExternalLinks(False)
        self.setOpenLinks(False)
        self.setMinimumHeight(240)
        self.setObjectName("timelineBrowser")

    def addItem(self, text: str) -> None:
        self.append(str(text))

    def scrollToBottom(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())


class ConversationPage(_Page):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__("Conversation", "A chronological view of the current session and its observable task steps.")
        self.window = window
        card, layout = self.add_card("Timeline")
        self.timeline = _RichTimelineBrowser()
        layout.addWidget(self.timeline, 1)

        quick_composer = QFrame()
        quick_composer.setObjectName("composer")
        quick_layout = QHBoxLayout(quick_composer)
        quick_layout.setContentsMargins(10, 6, 8, 6)
        quick_layout.setSpacing(8)
        self.quick_input = QLineEdit()
        self.quick_input.setObjectName("heroInput")
        self.quick_input.setPlaceholderText("Send a message or command…")
        self.quick_input.returnPressed.connect(self._submit_quick_message)
        quick_send = QPushButton("Send")
        quick_send.setObjectName("sendButton")
        quick_send.clicked.connect(self.quick_input.returnPressed.emit)
        quick_layout.addWidget(self.quick_input, 1)
        quick_layout.addWidget(quick_send)
        layout.addWidget(quick_composer)

        self.steps_card, steps_layout = self.add_card("Live task steps")
        self.steps = QTreeWidget()
        self.steps.setHeaderLabels(["Step", "Status", "Evidence"])
        self.steps.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.steps.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.steps.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        steps_layout.addWidget(self.steps)

    def _submit_quick_message(self) -> None:
        text = self.quick_input.text().strip()
        if text:
            self.window.submit_text_from(text)
            self.quick_input.clear()

    def refresh(self, turns: tuple[ConversationTurn, ...], steps: tuple[LiveStep, ...]) -> None:
        self._set_timeline(render_timeline(turns))

        self.steps.clear()
        for step in steps:
            QTreeWidgetItem(self.steps, [step.description, step.status, step.detail])


    def _set_timeline(self, markup: str) -> None:
        bar = self.timeline.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 30
        previous = bar.value()
        self.timeline.setHtml(markup)
        bar.setValue(bar.maximum() if at_bottom else previous)


class ActivityPage(ConversationPage):
    def __init__(self, window: "AsherMainWindow") -> None:
        super().__init__(window)
        self._activity_signature = None
        self.steps_card.hide()
        self.title_label.setText('Activity')
        self.subtitle_label.setText('Conversation, current execution steps, and redacted audit events.')
        self.window = window
        card, layout = self.add_card("Audit history")
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Time", "Event", "Result", "Details"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

    def refresh(self, records: tuple[AuditRecord, ...], turns: tuple[ConversationTurn, ...] = (), steps: tuple[LiveStep, ...] = ()) -> None:
        signature = (tuple(records), tuple(turns), tuple(steps))
        if signature == self._activity_signature:
            return
        self._activity_signature = signature
        self.steps.clear()
        for step in steps:
            QTreeWidgetItem(self.steps, [step.description, step.status, step.detail])
        self._set_timeline(render_timeline(turns, steps, records))
        self.table.setRowCount(0)
        for record in records:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = (
                record.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                record.event,
                record.result,
                json.dumps(dict(record.details), ensure_ascii=False),
            )
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))


def render_timeline(turns: tuple[ConversationTurn, ...], steps: tuple[LiveStep, ...] = (), records: tuple[AuditRecord, ...] = ()) -> str:
    """Order timestamped evidence; show untimed live steps as current execution."""
    events = []
    for turn in turns:
        events.append((turn.timestamp, turn.sender, (format_tool_outcome_html(turn) if getattr(turn, "kind", "") == "tool" else format_message_html(turn.message))))
    for record in records:
        detail = json.dumps(dict(record.details), ensure_ascii=False)
        events.append((record.timestamp, f'{record.event} - {record.result}', html.escape(detail)))
    parts = []
    for timestamp, title, body in sorted(events, key=lambda event: event[0].timestamp()):
        parts.append(f'<div style="background:{PALETTE["surface"]}; padding:12px; border-radius:{RADII["card"]}px; margin-bottom:8px;">'
                     f'<p style="color:{PALETTE["accent"]}; font-size:{TYPE_SIZES["metadata"]}px;">{html.escape(title)} - {timestamp.strftime("%H:%M:%S")}</p>'
                     f'<div style="color:{PALETTE["primary"]}; font-size:{TYPE_SIZES["body"]}px;">{body}</div></div>')
    if steps:
        parts.append('<h3>Current execution</h3>')
    for step in steps:
        parts.append(f'<p><strong>{html.escape(step.description)}</strong> - {html.escape(format_header(step.status))}<br>{html.escape(step.detail)}</p>')
    return ''.join(parts) or '<p>No activity in this session yet.</p>'
