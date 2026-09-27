"""Conversation-first Home view; presentation only, using the existing controller."""
from __future__ import annotations
import html
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser


def install(home) -> None:
    root = home.layout()
    root.removeWidget(home.scroll)
    root.removeWidget(home.composer)
    root.removeWidget(home.last_reply)
    home.scroll.hide()
    home.last_reply.hide()
    home._chat_signature = None
    home._companion_view = False

    top = QHBoxLayout()
    top.setContentsMargins(22, 10, 22, 0)
    section = QLabel('Asher')
    section.setObjectName('homeSection')
    top.addWidget(section)
    top.addStretch()
    home.view_switch = QPushButton('Companion view')
    home.view_switch.setObjectName('quietButton')
    home.view_switch.setCheckable(True)
    home.view_switch.clicked.connect(home.set_companion_view)
    home.companion_listen = QPushButton('Start listening')
    home.companion_listen.setObjectName('quietButton')
    home.companion_listen.clicked.connect(home.listen_button.click)
    home.companion_listen.hide()
    top.addWidget(home.companion_listen)
    top.addWidget(home.view_switch)
    root.addLayout(top)

    home.chat_panel = QWidget()
    box = QVBoxLayout(home.chat_panel)
    box.setContentsMargins(28, 8, 28, 24)
    box.setSpacing(18)
    home._chat_top_space = box.addStretch(3)
    home.welcome_title = QLabel('What can I help you with?')
    home.welcome_title.setObjectName('welcomeTitle')
    home.welcome_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.addWidget(home.welcome_title)

    home.chat_history = QTextBrowser()
    home.chat_history.setObjectName('chatHistory')
    home.chat_history.setOpenExternalLinks(False)
    home.chat_history.setOpenLinks(False)
    home.chat_history.setAccessibleName('Conversation with Asher')
    home.chat_history.setMaximumWidth(820)
    home.chat_history.hide()
    box.addWidget(home.chat_history, 5, Qt.AlignmentFlag.AlignHCenter)

    home.composer.setMaximumWidth(820)
    home.composer.setMinimumWidth(420)
    home.input.setPlaceholderText('Message Asher')
    home.send_button.setText('↑')
    home.send_button.setAccessibleName('Send message')
    home.send_button.setToolTip('Send message (Enter)')
    # The editor and its original returnPressed/clicked connections are reused.
    for label in home.composer.findChildren(QLabel):
        label.hide()
    box.addWidget(home.composer, 0, Qt.AlignmentFlag.AlignHCenter)

    home.suggestions = QWidget()
    suggestions = QHBoxLayout(home.suggestions)
    suggestions.setContentsMargins(0, 0, 0, 0)
    for label, text in [('Ask a question', 'Explain machine learning in simple terms'),
                        ('Open an app', 'Open calculator'), ('Search the web', 'Search Google for ')]:
        button = QPushButton(label)
        button.setObjectName('suggestion')
        button.clicked.connect(lambda checked=False, text=text: (home.input.setText(text), home.input.setFocus()))
        suggestions.addWidget(button)
    box.addWidget(home.suggestions, 0, Qt.AlignmentFlag.AlignHCenter)
    actions = QHBoxLayout()
    actions.addStretch()
    home.listen_button.setObjectName('voiceStart')
    actions.addWidget(home.listen_button)
    actions.addStretch()
    box.addLayout(actions)
    home.home_status = QLabel('')
    home.home_status.setObjectName('homeStatus')
    home.home_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
    home.home_status.setWordWrap(True)
    box.addWidget(home.home_status)
    box.addStretch(4)
    root.addWidget(home.chat_panel, 1)
    root.addWidget(home.scroll, 1)


def select_view(home, enabled: bool) -> None:
    home._companion_view = bool(enabled)
    home.view_switch.setChecked(bool(enabled))
    home.view_switch.setText('Back to chat' if enabled else 'Companion view')
    home.companion_listen.setVisible(enabled)
    home.chat_panel.setVisible(not enabled)
    home.scroll.setVisible(enabled)
    if enabled:
        home.companion_host.resume_rendering()
    else:
        home.companion_host.pause_rendering()


def refresh_chat(home, turns) -> None:
    signature = tuple((str(t.sender), str(t.message)) for t in turns)[-100:]
    if signature == home._chat_signature:
        return
    home._chat_signature = signature
    active = bool(signature)
    home.welcome_title.setVisible(not active)
    home.suggestions.setVisible(not active)
    home.chat_history.setVisible(active)
    layout = home.chat_panel.layout()
    layout.setStretch(0, 0 if active else 3)
    layout.setStretch(layout.count()-1, 0 if active else 4)
    parts = []
    for sender, message in signature:
        who = html.escape(sender)
        body = html.escape(message).replace('\n', '<br>')
        is_user = who.casefold() in {'you', 'user'}
        badge_color = '#94a3b8' if is_user else '#38bdf8'
        bg_color = 'rgba(255, 255, 255, 0.04)' if is_user else 'rgba(56, 189, 248, 0.07)'
        border_color = 'rgba(255, 255, 255, 0.08)' if is_user else 'rgba(56, 189, 248, 0.22)'
        parts.append(
            f'<div style="margin:10px 0; padding:12px 16px; background:{bg_color}; border:1px solid {border_color}; border-radius:12px;">'
            f'<p style="font-size:10px; font-weight:700; color:{badge_color}; margin:0 0 6px 0; letter-spacing:1px; text-transform:uppercase;">{who}</p>'
            f'<p style="font-size:14px; color:#f8fafc; line-height:1.5; margin:0;">{body}</p></div>'
        )
    bar = home.chat_history.verticalScrollBar()
    at_bottom = bar.value() >= bar.maximum()-30
    previous = bar.value()
    home.chat_history.setHtml(''.join(parts))
    bar.setValue(bar.maximum() if at_bottom else previous)


def resize_columns(home) -> None:
    width = max(320, min(760, home.width() - 96))
    home.composer.setFixedWidth(width)
    home.chat_history.setFixedWidth(width)
