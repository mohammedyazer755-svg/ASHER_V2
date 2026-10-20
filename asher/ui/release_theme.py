"""Global QSS generated from the authoritative ASHER tokens.

DROPTEST-inspired minimalist light editorial design with clean hairline borders.
"""
from string import Template
from .theme_tokens import FONT_FAMILY, PALETTE, RADII, TYPE_SIZES, SPACING


def build_stylesheet() -> str:
    values = dict(PALETTE)
    values.update(font=FONT_FAMILY, **TYPE_SIZES)
    values.update(radius=RADII['control'], card_radius=RADII['card'])
    values.update({f's{size}': size for size in SPACING})
    return Template(r"""
QWidget { font-family: $font; font-size: ${body}px; color: $primary; background: transparent;
 selection-background-color: $elevated; selection-color: $primary; }
QMainWindow, QDialog, QWidget#workspace, QWidget#homeCanvas, QFrame#workspaceShell { background: $canvas; }
QFrame#sidebar { background: $surface; border: none; border-right: 1px solid $border; }
QFrame#header { background: $canvas; border: none; border-bottom: 1px solid $border; min-height: 56px; max-height: 64px; }
QFrame#card, QFrame#hero, QFrame#voicePanel, QFrame#capabilityShelf, QFrame#trustCluster,
QFrame#statTile, QFrame#sidebarCore, QFrame#companionSelectorPill, QWidget#voiceActionBar,
QFrame#composer, QGroupBox { background: $surface; border: 1px solid $border; border-radius: ${card_radius}px; }
QFrame#orbPresentation { background: $canvas; border: none; }
QLabel#pageTitle, QLabel#welcomeTitle, QLabel#studioTitle, QLabel#heroTitle { font-size: ${page_title}px; font-weight: 700; color: $primary; }
QLabel#brand { font-size: ${card_header}px; font-weight: 700; letter-spacing: 1.5px; color: $primary; }
QLabel#homeSection { font-size: ${metadata}px; font-weight: 600; letter-spacing: 1.2px; text-transform: uppercase; color: $secondary; }
QLabel#muted, QLabel#subtitle, QLabel#heroDescription, QLabel#heroMessage,
QLabel#studioSubtitle, QLabel#heroSubtitle { color: $secondary; }
QLabel#homeStatus, QLabel#micStatus, QLabel#statusChip, QLabel#composerHint,
QLabel#sidebarCoreText, QLabel#brandSub, QLabel#companionSelectorLabel { color: $secondary; font-size: ${metadata}px; }
QLabel#state, QLabel#heroState, QLabel#eyebrow, QLabel#panelKicker,
QLabel#sectionKicker, QLabel#sidebarCoreTitle { color: $accent; font-size: ${metadata}px; font-weight: 600; text-transform: uppercase; letter-spacing: 1px; }
QPushButton { background: $canvas; border: 1px solid $border; border-radius: ${radius}px;
 padding: ${s8}px ${s16}px; min-height: ${s24}px; color: $primary; font-weight: 500; }
QPushButton:hover { background: $elevated; border-color: $secondary; }
QPushButton:checked { background: $elevated; border-color: $primary; color: $primary; font-weight: 600; }
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1.5px solid $primary; }
QPushButton#primary, QPushButton#sendButton, QPushButton#voiceStart { background: $primary; color: $canvas; border-color: $primary; font-weight: 600; }
QPushButton#voiceStart { padding: ${s12}px ${s24}px; font-size: ${body}px; border-radius: 9999px; }
QPushButton#sendButton { border-radius: 9999px; min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px; padding: 0; }
QPushButton#primary:hover, QPushButton#sendButton:hover, QPushButton#voiceStart:hover { opacity: 0.9; background: #27272a; border-color: #27272a; }
QPushButton#dangerButton { background: transparent; color: $danger; border: 1px solid $border; font-size: ${metadata}px; }
QPushButton#dangerButton:hover { background: #fef2f2; border-color: $danger; }
QPushButton#taskStopActive { background: $danger; color: $canvas; border-color: $danger; font-weight: 600; border-radius: 9999px; }
QPushButton#taskStopIdle { background: transparent; color: $secondary; border-color: $border; }
QPushButton#sidebarToggle { background: transparent; border-color: transparent; padding: ${s4}px; min-width: 24px; max-width: 32px; color: $secondary; }
QPushButton#sidebarToggle:hover { background: $elevated; border-color: $border; color: $primary; }
QPushButton#nav { text-align: left; padding: ${s8}px ${s12}px ${s8}px 40px; color: $secondary; border: none; border-radius: ${radius}px; font-weight: 500; }
QPushButton#nav:hover { background: $elevated; color: $primary; }
QPushButton#nav:checked { color: $primary; background: $elevated; font-weight: 600; border: 1px solid $border; }
QPushButton#suggestion { padding: ${s8}px ${s16}px; border-radius: 9999px; background: $canvas; border: 1px solid $border; color: $primary; font-weight: 500; }
QPushButton#suggestion:hover { background: $elevated; border-color: $primary; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#sendButton:disabled,
QPushButton#voiceStart:disabled, QPushButton#dangerButton:disabled { color: $secondary; background: $elevated; border-color: $border; opacity: 0.5; }
QLineEdit, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QTreeWidget, QComboBox,
QSpinBox, QDoubleSpinBox { background: $canvas; border: 1px solid $border; border-radius: ${radius}px; padding: ${s8}px; color: $primary; }
QLineEdit#heroInput { border: none; background: transparent; min-height: 32px; color: $primary; font-size: ${body}px; }
QTextBrowser#chatHistory { background: $canvas; border: none; padding: ${s8}px; }
QHeaderView::section { background: $elevated; color: $secondary; border: none; padding: ${s8}px ${s12}px; font-weight: 600; }
QGroupBox { margin-top: ${s16}px; padding: ${s16}px; border: 1px solid $border; }
QGroupBox::title { subcontrol-origin: margin; left: ${s12}px; padding: 0 ${s4}px; color: $primary; font-weight: 600; }
QProgressBar#micMeter { background: $elevated; border: 1px solid $border; border-radius: ${radius}px; min-height: 6px; max-height: 6px; }
QProgressBar#micMeter::chunk { background: $accent; border-radius: ${radius}px; }
QScrollBar:vertical { background: transparent; width: 6px; }
QScrollBar::handle:vertical { background: #cbd5e1; min-height: ${s24}px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: #94a3b8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTabWidget::pane { border: 1px solid $border; border-radius: ${card_radius}px; background: $canvas; }
QTabBar::tab { background: $surface; color: $secondary; padding: ${s12}px ${s16}px; border-bottom: 2px solid $border; font-weight: 500; }
QTabBar::tab:selected { color: $primary; font-weight: 600; border-bottom: 2px solid $primary; background: $canvas; }
QTabBar::tab:hover { background: $elevated; }
QPushButton:focus, QPushButton#nav:focus, QPushButton#primary:focus, QPushButton#voiceStart:focus,
QPushButton#suggestion:focus, QPushButton#dangerButton:focus, QLineEdit:focus, QLineEdit#heroInput:focus,
QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTableWidget:focus, QTreeWidget:focus, QListWidget:focus, QTabBar::tab:focus, QSlider:focus, QScrollBar:focus {
 border: 1.5px solid $primary; }
QCheckBox:focus, QRadioButton:focus { border: 1.5px solid $primary; border-radius: ${radius}px; }
QCheckBox::indicator, QRadioButton::indicator { width:16px; height:16px; border:1px solid $border; background:$canvas; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background:$primary; }
QLabel#privacyBadge { color: $secondary; background: $canvas; border: 1px solid $border; border-radius:${radius}px; padding:4px 8px; font-size:${metadata}px; font-weight: 500; }
QToolTip { background: #18181b; color: #fafafa; border: 1px solid #27272a; padding: ${s8}px; border-radius: 6px; }
""").substitute(values)


RELEASE_STYLE = build_stylesheet()
