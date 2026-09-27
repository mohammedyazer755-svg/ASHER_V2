"""Cinematic Glassmorphism Dark Theme for ASHER.

Palette: Deep obsidian space (#080b11), Smoke-violet glass (#0c101c),
Electric Cyan (#38bdf8), Vibrant Violet (#818cf8), and Slate (#94a3b8).
"""

RELEASE_STYLE = r'''
/* =========================================================================
   GLOBAL FOUNDATION & TYPOGRAPHY
   ========================================================================= */
QWidget {
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", -apple-system, sans-serif;
    font-size: 13px;
    color: #e2e8f0;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}

QMainWindow, QWidget#workspace, QWidget#homeCanvas {
    background: #080b11;
}

QFrame#workspaceShell {
    background: #080b11;
    border: none;
}

/* =========================================================================
   SIDEBAR & BRANDING
   ========================================================================= */
QFrame#sidebar {
    background: #0a0e1a;
    border: none;
    border-right: 1px solid rgba(255, 255, 255, 0.07);
}

QLabel#brand {
    color: #f8fafc;
    font-size: 19px;
    font-weight: 700;
    letter-spacing: 2px;
}

QLabel#brandSub {
    color: #38bdf8;
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 1.5px;
}

QPushButton#nav {
    background: transparent;
    color: #94a3b8;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 10px 14px 10px 40px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
    min-height: 22px;
}

QPushButton#nav:hover {
    background: rgba(255, 255, 255, 0.05);
    color: #f1f5f9;
}

QPushButton#nav:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(56, 189, 248, 0.16), stop:1 rgba(129, 140, 248, 0.08));
    color: #38bdf8;
    border: 1px solid rgba(56, 189, 248, 0.35);
    font-weight: 600;
}

QFrame#sidebarCore {
    background: rgba(15, 23, 42, 0.65);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 12px;
}

QLabel#sidebarCoreTitle {
    color: #38bdf8;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.2px;
}

QLabel#sidebarCoreText {
    color: #64748b;
    font-size: 11px;
}

/* =========================================================================
   HEADER & TRUST INDICATORS
   ========================================================================= */
QFrame#header {
    background: #0a0e1a;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    min-height: 56px;
    max-height: 64px;
}

QLabel#state {
    color: #38bdf8;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 1px;
}

QLabel#muted, QLabel#subtitle {
    color: #94a3b8;
    font-size: 12px;
}

QFrame#trustCluster {
    background: rgba(15, 23, 42, 0.8);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
}

QLabel#statusChip {
    background: transparent;
    border: none;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.5px;
}

/* =========================================================================
   HERO / COMPANION PRESENTATION
   ========================================================================= */
QFrame#hero {
    background: qradialgradient(
        cx: 0.65, cy: 0.40, radius: 0.90,
        fx: 0.65, fy: 0.40,
        stop: 0 rgba(56, 189, 248, 0.12),
        stop: 0.35 rgba(129, 140, 248, 0.07),
        stop: 0.70 rgba(15, 23, 42, 0.95),
        stop: 1 rgba(10, 14, 26, 0.98)
    );
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 20px;
}

QFrame#orbPresentation {
    background: qradialgradient(
        cx: 0.50, cy: 0.50, radius: 0.65,
        fx: 0.50, fy: 0.50,
        stop: 0 rgba(56, 189, 248, 0.15),
        stop: 0.5 rgba(129, 140, 248, 0.06),
        stop: 1 rgba(0, 0, 0, 0)
    );
    border: none;
}

QLabel#studioTitle, QLabel#heroTitle {
    color: #f8fafc;
    font-size: 32px;
    font-weight: 700;
    letter-spacing: 0.5px;
}

QLabel#studioSubtitle, QLabel#heroSubtitle {
    color: #94a3b8;
    font-size: 14px;
    font-weight: 400;
}

QLabel#heroDescription {
    color: #94a3b8;
    font-size: 13px;
    line-height: 1.5;
}

QLabel#heroState {
    color: #38bdf8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.5px;
}

QLabel#heroMessage {
    color: #cbd5e1;
    font-size: 12px;
}

QFrame#companionSelectorPill {
    background: rgba(15, 23, 42, 0.85);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 16px;
}

QLabel#companionSelectorLabel {
    color: #64748b;
    font-size: 10px;
    font-weight: 600;
}

QPushButton#companionSelectorBtn {
    color: #94a3b8;
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#companionSelectorBtn:hover {
    color: #f8fafc;
    background: rgba(255, 255, 255, 0.06);
}

QPushButton#companionSelectorBtn:checked {
    background: #38bdf8;
    color: #04101e;
    font-weight: 700;
}

/* =========================================================================
   COMPOSER / INPUT BAR
   ========================================================================= */
QFrame#composer {
    background: #0f1526;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 16px;
}

QFrame#composer:focus-within {
    border: 1px solid #38bdf8;
    background: #111a30;
}

QLineEdit#heroInput {
    background: transparent;
    color: #f8fafc;
    border: none;
    font-size: 14px;
    min-height: 38px;
    padding: 4px 10px;
}

QLabel#composerHint {
    color: #64748b;
    font-size: 11px;
}

QLabel#composerArrow {
    color: #38bdf8;
    font-size: 20px;
}

QLabel#replyPreview {
    background: rgba(15, 23, 42, 0.85);
    color: #e2e8f0;
    border: none;
    border-left: 3px solid #38bdf8;
    border-radius: 8px;
    padding: 10px 14px;
}

/* =========================================================================
   BUTTONS & ACTIONS
   ========================================================================= */
QPushButton {
    background: #131b2e;
    color: #e2e8f0;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 500;
    min-height: 18px;
}

QPushButton:hover {
    background: #1a253e;
    color: #f8fafc;
    border-color: rgba(56, 189, 248, 0.35);
}

QPushButton:pressed {
    background: #101726;
}

QPushButton:disabled {
    background: #0a0e18;
    color: #475569;
    border-color: rgba(255, 255, 255, 0.04);
}

QPushButton#primary, QPushButton#sendButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38bdf8, stop:1 #818cf8);
    color: #04101e;
    border: none;
    border-radius: 9px;
    padding: 10px 20px;
    font-weight: 700;
    font-size: 13px;
}

QPushButton#primary:hover, QPushButton#sendButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #56ccf8, stop:1 #99a2f9);
}

QPushButton#dangerButton {
    background: #ef4444;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    font-weight: 700;
    letter-spacing: 0.5px;
}

QPushButton#dangerButton:hover {
    background: #dc2626;
}

QPushButton#secondaryAction, QPushButton#quietButton, QPushButton#voiceStart {
    background: rgba(255, 255, 255, 0.04);
    color: #94a3b8;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
}

QPushButton#secondaryAction:hover, QPushButton#quietButton:hover, QPushButton#voiceStart:hover {
    background: rgba(255, 255, 255, 0.08);
    color: #f8fafc;
}

QPushButton#suggestion {
    background: rgba(15, 23, 42, 0.7);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    color: #94a3b8;
    font-size: 12px;
    padding: 6px 14px;
}

QPushButton#suggestion:hover {
    background: rgba(56, 189, 248, 0.10);
    border-color: rgba(56, 189, 248, 0.35);
    color: #38bdf8;
}

/* =========================================================================
   CARDS, TABLES, LISTS & EDITORS (DARK OBSIDIAN)
   ========================================================================= */
QLabel#pageTitle {
    color: #f8fafc;
    font-size: 24px;
    font-weight: 700;
}

QFrame#card, QGroupBox {
    background: #0c1222;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
}

QFrame#card:hover {
    border-color: rgba(56, 189, 248, 0.25);
}

QGroupBox {
    margin-top: 14px;
    padding: 16px;
    font-weight: 600;
    color: #f8fafc;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: #38bdf8;
    background: transparent;
}

QLineEdit, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QComboBox, QSpinBox, QDoubleSpinBox, QTreeWidget {
    background: #090d18;
    color: #f1f5f9;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 6px 8px;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #38bdf8;
    background: #0d1322;
}

QHeaderView::section {
    background: #0e1424;
    color: #94a3b8;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    padding: 9px 12px;
    font-weight: 600;
    font-size: 11px;
    letter-spacing: 0.5px;
}

QTableWidget {
    gridline-color: rgba(255, 255, 255, 0.05);
}

QTableWidget::item:selected, QListWidget::item:selected {
    background: rgba(56, 189, 248, 0.18);
    color: #f8fafc;
}

QTextBrowser#chatHistory {
    background: #080b11;
    border: none;
    padding: 16px;
    selection-background-color: #2563eb;
}

/* =========================================================================
   SCROLLBAR & TOOLTIP
   ========================================================================= */
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #334155;
    border-radius: 3px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QToolTip {
    color: #f8fafc;
    background: #0f172a;
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 6px;
    padding: 6px 10px;
}
'''
