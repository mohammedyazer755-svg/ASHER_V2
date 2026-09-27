"""Conversation-first Home view; presentation only, using the existing controller."""
from __future__ import annotations
import html
import re
import math
from .theme_tokens import PALETTE, TYPE_SIZES, RADII, MONOSPACE_FAMILY
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QProgressBar


def format_message_html(text: str) -> str:
    """Render escaped message content using shared colors and type sizes."""
    c = PALETTE
    mono = html.escape(MONOSPACE_FAMILY, quote=True)
    escaped = html.escape(text)
    blocks = []
    def block(match):
        code = match.group(1).strip()
        blocks.append(f'<pre style="background:{c["surface"]}; padding:12px; font-family:{mono}; font-size:{TYPE_SIZES["body"]}px; color:{c["accent"]};"><code>{code}</code></pre>')
        return f'\x00{len(blocks)-1}\x00'
    escaped = re.sub(r'```(?:[a-zA-Z0-9_-]+)?\n?(.*?)```', block, escaped, flags=re.DOTALL)
    escaped = re.sub(r'`([^`]+)`', lambda m: f'<code style="background:{c["surface"]}; font-family:{mono}; color:{c["accent"]};">{m.group(1)}</code>', escaped)
    escaped = re.sub(r'\*\*([^*]+)\*\*', lambda m: f'<strong>{m.group(1)}</strong>', escaped)
    escaped = re.sub(r'\*([^*]+)\*', lambda m: f'<em>{m.group(1)}</em>', escaped)
    parts = []
    for line in escaped.splitlines():
        if re.fullmatch(r'\x00\d+\x00', line):
            parts.append(blocks[int(line[1:-1])])
        elif line.startswith(('- ', '* ')):
            parts.append(f'<p style="margin:0 0 4px 16px;">\u2022 {line[2:]}</p>')
        else:
            parts.append(f'<p style="margin:0 0 8px 0; line-height:1.55;">{line}</p>')
    result = ''.join(parts)
    return re.sub(r'\x00(\d+)\x00', lambda m: blocks[int(m.group(1))], result)


def tool_outcome_label(turn):
    status = str(getattr(turn, 'status', 'unknown'))
    evidence = getattr(turn, 'evidence', ())
    dry = getattr(turn, 'dry_run', False) or any(item.get('kind') == 'dry_run' for item in evidence)
    verified = getattr(turn, 'tool_success', None) is not False and status in {'verified', 'success', 'completed', 'ok'} and bool(evidence) and not dry
    prefix = 'Dry run' if dry else '\u2714' if verified else 'Failed' if getattr(turn, 'tool_success', None) is False and status == 'verified' else status.replace('_', ' ').capitalize()
    pid = next((item.get('process_id') for item in evidence if item.get('process_id')), None)
    return f"{prefix} {turn.message}" + (f" [PID {pid}]" if pid and verified else '')


def format_tool_outcome_html(turn):
    name = html.escape(str(getattr(turn, 'tool_name', 'Tool')))
    label = html.escape(tool_outcome_label(turn))
    return (f'<div style="background:{PALETTE["elevated"]}; padding:12px;">'
            f'<p style="color:{PALETTE["accent"]};">{name}</p><strong>{label}</strong></div>')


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
    top.setContentsMargins(24, 12, 24, 0)
    section = QLabel('ASHER \u2022 Ready to help')
    home.status_header = section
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
    box.setContentsMargins(24, 8, 24, 24)
    box.setSpacing(16)
    home._chat_top_space = box.addStretch(0)
    
    home.welcome_title = QLabel('Speak a command or type below.')
    home.welcome_title.setObjectName('welcomeTitle')
    home.welcome_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.addWidget(home.welcome_title)

    home.chat_history = QTextBrowser()
    home.chat_history.setObjectName('chatHistory')
    home.chat_history.setOpenExternalLinks(False)
    home.chat_history.setOpenLinks(False)
    home.chat_history.setAccessibleName('Conversation with Asher')
    home.chat_history.setMaximumWidth(840)
    home.chat_history.hide()
    box.addWidget(home.chat_history, 5, Qt.AlignmentFlag.AlignHCenter)

    home.composer.setMaximumWidth(840)
    home.composer.setMinimumWidth(0)
    home.input.setToolTip('Type a message and press Enter to send')
    home.input.setPlaceholderText('Ask Asher anything or type a command…')
    home.send_button.setText('↑')
    home.send_button.setAccessibleName('Send message')
    home.send_button.setToolTip('Send message (Enter)')
    # The editor and its original returnPressed/clicked connections are reused.
    for label in home.composer.findChildren(QLabel):
        label.hide()
    home.voice_bar = QWidget()
    home.voice_bar.setObjectName('voiceActionBar')
    voice_layout = QHBoxLayout(home.voice_bar)
    voice_layout.setContentsMargins(16, 12, 16, 12)
    voice_layout.setSpacing(16)
    home.listen_button.setObjectName('voiceStart')
    home.listen_button.setText('Talk to Asher')
    voice_layout.addWidget(home.listen_button)
    home.ptt_button = QPushButton('Hold to talk')
    home.ptt_button.setProperty('pushToTalk', True)
    home.ptt_button.setToolTip('Hold to record; release to send (speaker authentication required)')
    home.ptt_button.pressed.connect(home.window.start_push_to_talk)
    home.ptt_button.released.connect(home.window.end_push_to_talk)
    voice_layout.addWidget(home.ptt_button)
    home.stop_button = QPushButton('Stop')
    home.stop_button.setToolTip('Cancel current request and speech (Esc)')
    home.stop_button.clicked.connect(home.window.stop_current_task)
    voice_layout.addWidget(home.stop_button)
    mic_column = QVBoxLayout()
    home.mic_status = QLabel('Microphone off')
    home.mic_status.setObjectName('micStatus')
    home.mic_meter = QProgressBar()
    home.mic_meter.setObjectName('micMeter')
    home.mic_meter.setRange(0, 100)
    home.mic_meter.setValue(0)
    home.mic_meter.setTextVisible(False)
    home.mic_meter.setAccessibleName('Microphone input level')
    mic_column.addWidget(home.mic_status)
    mic_column.addWidget(home.mic_meter)
    voice_layout.addLayout(mic_column, 1)
    box.addWidget(home.voice_bar, 0, Qt.AlignmentFlag.AlignHCenter)
    box.addWidget(home.composer, 0, Qt.AlignmentFlag.AlignHCenter)

    home.suggestions = QWidget()
    suggestions = QHBoxLayout(home.suggestions)
    suggestions.setContentsMargins(0, 0, 0, 0)
    suggestions.setSpacing(8)
    for label, text in [('Explain a concept', 'Explain quantum computing in simple terms'),
                        ('Open an app', 'Open calculator'),
                        ('Search the web', 'Search Google for '),
                        ('Local memory', 'Remember that project review is on Friday')]:
        button = QPushButton(label)
        button.setObjectName('suggestion')
        button.clicked.connect(lambda checked=False, text=text: (home.input.setText(text), home.input.setFocus()))
        suggestions.addWidget(button)
    box.addWidget(home.suggestions, 0, Qt.AlignmentFlag.AlignHCenter)
    
    home.home_status = QLabel('')
    home.home_status.setObjectName('homeStatus')
    home.home_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
    home.home_status.setWordWrap(True)
    box.addWidget(home.home_status)
    box.addStretch(1)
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
    turns = tuple(turns)[-100:]
    signature = turns
    if signature == home._chat_signature:
        return
    home._chat_signature = signature
    active = bool(signature)
    home.welcome_title.setVisible(not active)
    home.suggestions.setVisible(not active)
    home.chat_history.setVisible(active)
    layout = home.chat_panel.layout()
    layout.setStretch(0, 0)
    layout.setStretch(layout.count()-1, 0 if active else 1)
    parts = []
    for turn in turns:
        who = turn.sender
        formatted_body = format_tool_outcome_html(turn) if getattr(turn, "kind", "") == "tool" else format_message_html(turn.message)
        is_user = who.casefold() in {'you', 'user'}
        badge_color = PALETTE['secondary'] if is_user else PALETTE['accent']
        bg_color = PALETTE['elevated'] if is_user else PALETTE['surface']
        border_color = PALETTE['elevated']
        parts.append(
            f'<div style="margin:12px 0; padding:14px 18px; background:{bg_color}; border:1px solid {border_color}; border-radius:{RADII["card"]}px;">'
            f'<p style="font-size:{TYPE_SIZES["metadata"]}px; font-weight:700; color:{badge_color}; margin:0 0 6px 0; letter-spacing:1px; text-transform:uppercase;">{html.escape(who)}</p>'
            f'<div style="font-size:{TYPE_SIZES["body"]}px; color:{PALETTE["primary"]}; line-height:1.55;">{formatted_body}</div>'
            f'</div>'
        )
    bar = home.chat_history.verticalScrollBar()
    at_bottom = bar.value() >= bar.maximum()-30
    previous = bar.value()
    home.chat_history.setHtml(''.join(parts))
    bar.setValue(bar.maximum() if at_bottom else previous)


def resize_columns(home) -> None:
    width = max(320, min(840, home.width() - 96))
    home.composer.setFixedWidth(width)
    home.chat_history.setFixedWidth(width)
    home.voice_bar.setFixedWidth(width)


def refresh_voice(home, status) -> None:
    """Present real controller activity; never animate a fabricated input level."""
    stopped = bool(status.emergency_stopped)
    home.ptt_button.setEnabled(not stopped)
    active = bool(status.microphone_active) and not stopped
    state = status.state.value.replace('_', ' ')
    label = 'Stopped' if stopped else ('Ready to help' if state in {'idle', 'standby', 'ready'} else state.capitalize())
    home.status_header.setText(f'ASHER \u2022 {label}')
    home.mic_status.setText('Microphone stopped' if stopped else 'Microphone active' if active else 'Microphone off')
    try:
        level = float(getattr(status, 'microphone_level', 0.0)) if active else 0.0
    except (TypeError, ValueError):
        level = 0.0
    level = max(0.0, min(1.0, level)) if math.isfinite(level) else 0.0
    home.mic_meter.setValue(round(level * 100))
    home.mic_meter.setAccessibleDescription(f'Microphone input {round(level * 100)} percent')
