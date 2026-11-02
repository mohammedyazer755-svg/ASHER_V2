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
 selection-background-color: $accent; selection-color: $canvas; }
QMainWindow, QDialog, QWidget#workspace, QWidget#homeCanvas, QFrame#workspaceShell { background: $canvas; }
QFrame#sidebar, QFrame#header { background: $surface; border: none; }
QFrame#sidebar { border-right: 1px solid $elevated; }
QFrame#header { border-bottom: 1px solid $elevated; min-height: 56px; max-height: 64px; }
QFrame#card, QFrame#hero, QFrame#voicePanel, QFrame#capabilityShelf, QFrame#trustCluster,
QFrame#statTile, QFrame#sidebarCore, QFrame#companionSelectorPill, QWidget#voiceActionBar,
QFrame#composer, QGroupBox { background: $surface; border: 1px solid $elevated; border-radius: ${card_radius}px; }
QFrame#orbPresentation { background: $canvas; border: none; }
QLabel#pageTitle, QLabel#welcomeTitle, QLabel#studioTitle, QLabel#heroTitle { font-size: ${page_title}px; font-weight: 600; }
QLabel#brand, QLabel#homeSection { font-size: ${card_header}px; font-weight: 600; }
QLabel#muted, QLabel#subtitle, QLabel#heroDescription, QLabel#heroMessage,
QLabel#studioSubtitle, QLabel#heroSubtitle { color: $secondary; }
QLabel#homeStatus, QLabel#micStatus, QLabel#statusChip, QLabel#composerHint,
QLabel#sidebarCoreText, QLabel#brandSub, QLabel#companionSelectorLabel { color: $secondary; font-size: ${metadata}px; }
QLabel#state, QLabel#heroState, QLabel#eyebrow, QLabel#panelKicker,
QLabel#sectionKicker, QLabel#sidebarCoreTitle { color: $accent; font-size: ${metadata}px; }
QPushButton { background: $surface; border: 1px solid $elevated; border-radius: ${radius}px;
 padding: ${s8}px ${s16}px; min-height: ${s24}px; }
QPushButton:hover, QPushButton:checked { background: $elevated; border-color: $accent; }
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid $accent; }
QPushButton#primary, QPushButton#sendButton, QPushButton#voiceStart { background: $accent; color: $canvas; border-color: $accent; font-weight: 600; }
QPushButton#voiceStart { padding: ${s12}px ${s24}px; font-size: ${card_header}px; }
QPushButton#primary:hover, QPushButton#sendButton:hover, QPushButton#voiceStart:hover { background: $primary; border-color: $primary; }
QPushButton#dangerButton { background: rgba(239, 68, 68, 0.12); color: $danger_text; border: 1px solid rgba(239, 68, 68, 0.35); font-weight: 600; font-size: ${metadata}px; }
QPushButton#dangerButton:hover { background: rgba(239, 68, 68, 0.25); border-color: $danger; color: $primary; }
QPushButton#taskStopActive { background: $danger; color: $primary; border-color: $danger; font-weight: 700; }
QPushButton#taskStopIdle { background: transparent; color: $secondary; border-color: $elevated; }
QPushButton#sidebarToggle { background: transparent; border-color: transparent; padding: ${s4}px; min-width: 24px; max-width: 32px; }
QPushButton#sidebarToggle:hover { background: $elevated; border-color: $accent; }
QPushButton:checked { border-color: $accent; color: $accent; }
QPushButton#nav { text-align: left; padding: ${s12}px ${s12}px ${s12}px 40px; color: $secondary; border: none; }
QPushButton#nav:checked { color: $accent; background: $elevated; }
QPushButton#suggestion { padding: ${s12}px ${s16}px; border-radius: ${card_radius}px; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#sendButton:disabled,
QPushButton#voiceStart:disabled, QPushButton#dangerButton:disabled { color: $secondary; background: $elevated; border-color: $elevated; }
QLineEdit, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QTreeWidget, QComboBox,
QSpinBox, QDoubleSpinBox { background: $surface; border: 1px solid $elevated; border-radius: ${radius}px; padding: ${s8}px; }
QLineEdit#heroInput { border: none; background: transparent; min-height: 32px; }
QTextBrowser#chatHistory { background: $canvas; border: none; padding: ${s8}px; }
QHeaderView::section { background: $elevated; color: $secondary; border: none; padding: ${s8}px ${s12}px; }
QGroupBox { margin-top: ${s16}px; padding: ${s16}px; }
QGroupBox::title { subcontrol-origin: margin; left: ${s12}px; padding: 0 ${s4}px; }
QProgressBar#micMeter { background: $elevated; border: none; border-radius: ${radius}px; min-height: ${s8}px; max-height: ${s8}px; }
QProgressBar#micMeter::chunk { background: $accent; border-radius: ${radius}px; }
QScrollBar:vertical { background: transparent; width: ${s8}px; }
QScrollBar::handle:vertical { background: $secondary; min-height: ${s24}px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTabWidget::pane { border: 1px solid $elevated; border-radius: ${card_radius}px; background: $canvas; }
QTabBar::tab { background: $surface; color: $secondary; padding: ${s12}px ${s16}px; border-bottom: 2px solid $elevated; }
QTabBar::tab:selected { color: $accent; border-bottom: 2px solid $accent; }
QTabBar::tab:hover { background: $elevated; }
QPushButton:focus, QPushButton#nav:focus, QPushButton#primary:focus, QPushButton#voiceStart:focus,
QPushButton#suggestion:focus, QPushButton#dangerButton:focus, QLineEdit:focus, QLineEdit#heroInput:focus,
QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTableWidget:focus, QTreeWidget:focus, QListWidget:focus, QTabBar::tab:focus, QSlider:focus, QScrollBar:focus {
 border: 2px solid $accent; }
QCheckBox:focus, QRadioButton:focus { border: 2px solid $accent; border-radius: ${radius}px; }
QCheckBox::indicator, QRadioButton::indicator { width:16px; height:16px; border:1px solid $secondary; background:$surface; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background:$accent; }
QLabel#privacyBadge { color: $primary; background: $elevated; border: 1px solid $secondary; border-radius:${radius}px; padding:${s8}px; }
QToolTip { background: $surface; color: $primary; border: 1px solid $elevated; padding: ${s8}px; }
""").substitute(values)


RELEASE_STYLE = build_stylesheet()
