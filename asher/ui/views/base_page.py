"""ASHER base page presentation and UI wiring."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget, QScrollArea


def _card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    return frame


def _label(text: str, object_name: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if object_name:
        label.setObjectName(object_name)
    label.setWordWrap(True)
    return label


class _Page(QWidget):
    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(24, 24, 24, 24)
        self.body.setSpacing(16)
        self.scroll = scroll_area(content)
        root.addWidget(self.scroll)
        self.title_label = _label(title, 'pageTitle')
        self.subtitle_label = _label(subtitle, 'subtitle')
        self.subtitle_label.setVisible(bool(subtitle))
        self.body.addWidget(self.title_label)
        self.body.addWidget(self.subtitle_label)

    def add_card(self, title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        frame = _card()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        if title:
            layout.addWidget(_label(title, "subtitle"))
        self.body.addWidget(frame)
        return frame, layout


def scroll_area(content: QWidget) -> QScrollArea:
    """Consistent resizable wrapper for pages and settings tab content."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(content)
    return scroll


def format_header(state: str) -> str:
    """Readable display name without changing the controller state value."""
    return state.replace('_', ' ').capitalize()
