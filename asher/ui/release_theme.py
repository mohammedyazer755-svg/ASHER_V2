"""Global QSS generated from the authoritative ASHER tokens."""
from string import Template
from .theme_tokens import FONT_FAMILY, PALETTE, RADII, TYPE_SIZES, SPACING


def build_stylesheet() -> str:
    values = dict(PALETTE)
    values.update(font=FONT_FAMILY, **TYPE_SIZES)
    values.update(radius=RADII['control'], card_radius=RADII['card'])
    values.update({f's{size}': size for size in SPACING})
    return Template(r"""
QWidget { font-family: $font; font-size: ${body}px; color: $primary; background: transparent;
 selection-background-color: rgba(0, 229, 255, 0.30); selection-color: #00e5ff; }
QMainWindow, QDialog, QWidget#workspace, QWidget#homeCanvas, QFrame#workspaceShell { background: $canvas; }
QFrame#sidebar { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #030814, stop:1 #051020); border: none; border-right: 1px solid rgba(0, 229, 255, 0.18); }
QFrame#header { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #051022, stop:1 #030814); border: none; border-bottom: 1px solid rgba(0, 229, 255, 0.18); min-height: 56px; max-height: 64px; }
QFrame#card, QFrame#hero, QFrame#voicePanel, QFrame#capabilityShelf, QFrame#trustCluster,
QFrame#statTile, QFrame#companionSelectorPill, QWidget#voiceActionBar,
QFrame#composer { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(10, 26, 50, 0.78), stop:1 rgba(4, 12, 24, 0.88)); border: 1px solid rgba(0, 229, 255, 0.25); border-radius: ${card_radius}px; }
QFrame#sidebarCore { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(0, 229, 255, 0.08), stop:1 rgba(4, 14, 28, 0.85)); border: 1px solid rgba(0, 229, 255, 0.30); border-radius: 8px; }
QFrame#orbPresentation { background: $canvas; border: none; }
QGroupBox { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(8, 22, 44, 0.70), stop:1 rgba(4, 12, 24, 0.82)); border: 1px solid rgba(0, 229, 255, 0.22); border-radius: ${card_radius}px; margin-top: ${s16}px; padding: ${s16}px; font-weight: 700; color: $accent; }
QGroupBox::title { subcontrol-origin: margin; left: ${s12}px; padding: 0 ${s4}px; color: $accent; font-weight: 700; letter-spacing: 0.06em; }
QLabel#pageTitle, QLabel#welcomeTitle, QLabel#studioTitle, QLabel#heroTitle { font-size: ${page_title}px; font-weight: 700; color: $primary; }
QLabel#brand { font-size: ${card_header}px; font-weight: 700; color: $primary; letter-spacing: 0.10em; }
QLabel#brandSub { color: $accent; font-size: 10px; font-weight: 700; letter-spacing: 0.10em; }
QLabel#homeSection { font-size: ${card_header}px; font-weight: 700; color: $primary; }
QLabel#muted, QLabel#heroDescription, QLabel#heroMessage,
QLabel#studioSubtitle, QLabel#heroSubtitle { color: $secondary; }
QLabel#subtitle { color: $secondary; font-size: ${body}px; font-weight: 400; line-height: 1.4; }
QLabel#sectionHeader { color: $gold; font-size: 11px; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; }
QLabel#homeStatus, QLabel#micStatus, QLabel#statusChip, QLabel#composerHint,
QLabel#sidebarCoreText, QLabel#companionSelectorLabel { color: $secondary; font-size: ${metadata}px; }
QLabel#state, QLabel#heroState, QLabel#eyebrow, QLabel#panelKicker,
QLabel#sectionKicker, QLabel#sidebarCoreTitle { color: $accent; font-size: ${metadata}px; font-weight: 700; letter-spacing: 0.06em; }
QPushButton { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(8, 24, 46, 0.85), stop:1 rgba(4, 12, 26, 0.95)); border: 1px solid rgba(0, 229, 255, 0.30); border-radius: 6px;
 padding: 6px 14px; min-height: ${s24}px; color: $primary; font-weight: 600; }
QPushButton:hover { background: rgba(0, 229, 255, 0.16); border-color: $accent; color: $accent; }
QPushButton:pressed { background: rgba(0, 229, 255, 0.28); color: #ffffff; }
QPushButton:checked { background: rgba(0, 229, 255, 0.22); border-color: $accent; color: $accent; font-weight: 700; }
QPushButton#voiceModeToggle { padding: 6px 10px; font-size: 12px; }
QPushButton#voiceModeToggle:checked { background: rgba(0, 229, 255, 0.22); border-color: $accent; color: $accent; font-weight: 700; }
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid $accent; }
QPushButton#primary, QPushButton#sendButton, QPushButton#voiceStart { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent, stop:1 #0099cc); color: $canvas; border: 1px solid $accent; font-weight: 700; border-radius: 6px; letter-spacing: 0.04em; }
QPushButton#voiceStart { padding: 8px 18px; font-size: 14px; }
QPushButton#primary:hover, QPushButton#sendButton:hover, QPushButton#voiceStart:hover { background: #ffffff; border-color: #ffffff; color: $canvas; }
QPushButton#primary:pressed, QPushButton#sendButton:pressed, QPushButton#voiceStart:pressed { background: #00b4d8; color: $canvas; }
QPushButton#dangerButton { background: rgba(255, 51, 68, 0.14); color: $danger_text; border: 1px solid rgba(255, 51, 68, 0.45); font-weight: 700; font-size: ${metadata}px; border-radius: 6px; }
QPushButton#dangerButton:hover { background: rgba(255, 51, 68, 0.35); border-color: $danger; color: $primary; }
QPushButton#commandCenterButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 229, 255, 0.15), stop:1 rgba(0, 150, 220, 0.25)); color: $accent; font-weight: 700; font-size: 11px; letter-spacing: 0.08em; border: 1px solid $accent; border-radius: 6px; padding: 4px 14px; }
QPushButton#commandCenterButton:hover { background: $accent; color: $canvas; font-weight: 800; border-color: $accent; }
QPushButton#taskStopActive { background: $danger; color: $primary; border-color: $danger; font-weight: 700; }
QPushButton#taskStopIdle { background: transparent; color: $secondary; border-color: rgba(0, 229, 255, 0.20); }
QPushButton#sidebarToggle { background: rgba(0, 229, 255, 0.06); border: 1px solid rgba(0, 229, 255, 0.25); border-radius: 6px; padding: ${s4}px; min-width: 24px; max-width: 32px; color: $accent; font-weight: 700; }
QPushButton#sidebarToggle:hover { background: rgba(0, 229, 255, 0.20); border-color: $accent; color: #ffffff; }
QPushButton#nav { text-align: left; padding: 10px 12px 10px 40px; color: $secondary; border: none; border-radius: 6px; font-weight: 600; font-size: 13px; margin: 1px 0; }
QPushButton#nav:hover { color: $accent; background: rgba(0, 229, 255, 0.08); }
QPushButton#nav:checked { color: $accent; background: rgba(0, 229, 255, 0.16); border-left: 3px solid $accent; font-weight: 700; }
QPushButton#suggestion { padding: ${s12}px ${s16}px; border-radius: ${card_radius}px; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#sendButton:disabled,
QPushButton#voiceStart:disabled, QPushButton#dangerButton:disabled { color: $secondary; background: rgba(6, 16, 32, 0.6); border-color: rgba(0, 229, 255, 0.12); }
QLineEdit, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QTreeWidget, QComboBox,
QSpinBox, QDoubleSpinBox { background: rgba(4, 14, 28, 0.88); border: 1px solid rgba(0, 229, 255, 0.25); border-radius: 6px; padding: 6px 10px; color: $primary; font-size: 13px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 24px; border-left: 1px solid rgba(0, 229, 255, 0.20); }
QComboBox QAbstractItemView { background: #040e1c; color: $primary; border: 1px solid $accent; selection-background-color: rgba(0, 229, 255, 0.25); selection-color: $accent; }
QLineEdit#heroInput { border: none; background: transparent; min-height: 32px; }
QTextBrowser#chatHistory { background: $canvas; border: none; padding: ${s8}px; }
QHeaderView::section { background: rgba(8, 22, 44, 0.90); color: $accent; border: none; border-bottom: 1px solid rgba(0, 229, 255, 0.25); padding: ${s8}px ${s12}px; font-weight: 700; }
QProgressBar#micMeter { background: rgba(0, 229, 255, 0.08); border: 1px solid rgba(0, 229, 255, 0.20); border-radius: 4px; min-height: ${s8}px; max-height: ${s8}px; }
QProgressBar#micMeter::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $gold); border-radius: 4px; }
QScrollBar:vertical { background: transparent; width: ${s8}px; }
QScrollBar::handle:vertical { background: rgba(0, 229, 255, 0.35); border-radius: 4px; min-height: ${s24}px; }
QScrollBar::handle:vertical:hover { background: $accent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTabWidget::pane { border: 1px solid rgba(0, 229, 255, 0.24); border-radius: ${card_radius}px; background: rgba(4, 12, 24, 0.85); }
QTabBar::tab { background: rgba(4, 12, 24, 0.60); color: $secondary; padding: 10px 18px; border: none; border-bottom: 2px solid transparent; font-weight: 600; font-size: 12px; letter-spacing: 0.04em; }
QTabBar::tab:hover { color: $accent; background: rgba(0, 229, 255, 0.08); }
QTabBar::tab:selected { color: $accent; font-weight: 700; border-bottom: 2px solid $accent; background: rgba(0, 229, 255, 0.12); }
QPushButton:focus, QPushButton#nav:focus, QPushButton#primary:focus, QPushButton#voiceStart:focus,
QPushButton#suggestion:focus, QPushButton#dangerButton:focus, QLineEdit:focus, QLineEdit#heroInput:focus,
QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTableWidget:focus, QTreeWidget:focus, QListWidget:focus, QTabBar::tab:focus, QSlider:focus, QScrollBar:focus {
 border: 1px solid $accent; }
QCheckBox:focus, QRadioButton:focus { border: 1px solid $accent; border-radius: ${radius}px; }
QCheckBox::indicator, QRadioButton::indicator { width:16px; height:16px; border:1px solid rgba(0, 229, 255, 0.35); background: rgba(4, 14, 28, 0.88); border-radius: 3px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background: $accent; border-color: $accent; }
QLabel#privacyBadge { color: $accent; background: rgba(0, 229, 255, 0.08); border: 1px solid rgba(0, 229, 255, 0.40); border-radius: 12px; padding: 4px 12px; font-weight: 700; font-size: ${metadata}px; letter-spacing: 0.05em; }
QToolTip { background: #040e1c; color: $primary; border: 1px solid rgba(0, 229, 255, 0.45); padding: ${s8}px; border-radius: 4px; }
""").substitute(values)


RELEASE_STYLE = build_stylesheet()
