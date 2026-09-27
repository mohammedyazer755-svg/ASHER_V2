"""Final presentation layer: quiet surfaces, clear focus, readable contrast."""
RELEASE_STYLE = r'''
QMainWindow { background: #0b1019; }
QFrame#header { min-height: 70px; max-height: 82px; }
QToolTip { color: #e6edf6; background: #172333; border: 1px solid #395166; padding: 8px; }
QFrame#hero {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #172334, stop:1 #101722);
    border: 1px solid #304052; border-radius: 22px;
}
QFrame#orbPresentation {
    background: qradialgradient(cx:.50,cy:.45,radius:.62,fx:.50,fy:.45,stop:0 rgba(83,160,176,38),stop:1 rgba(0,0,0,0));
    border: 0;
}
QFrame#voicePanel, QFrame#capabilityShelf, QFrame#composer {
    background: #121c29; border: 1px solid #2c3b4c; border-radius: 16px;
}
QFrame#trustCluster { background: #111b27; border: 1px solid #2c3b4c; }
QFrame#statTile { background: #152131; border: 1px solid #2b3d50; }
QLabel#eyebrow, QLabel#panelKicker, QLabel#sectionKicker { color: #81d9cf; }
QLabel#heroState { color: #a4e9df; }
QLabel#heroDescription, QLabel#heroMessage, QLabel#panelMessage, QLabel#composerHint { color: #b7c5d5; }
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QComboBox:focus { border: 1px solid #84ddd2; }
QPushButton#companionSelectorBtn:checked { color: #ddfff9; background: #244c50; border: 1px solid #55988e; }
QPushButton#companionSelectorBtn:hover { background: #223442; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #3c5267; border-radius: 4px; min-height: 28px; }
'''

# Studio edition: neutral hierarchy and one high-contrast action color.
RELEASE_STYLE += r'''
QWidget { font-family: "Segoe UI", "Inter", sans-serif; font-size: 13px; color: #d9dfdf; }
QMainWindow, QWidget#workspace, QWidget#homeCanvas { background: #101416; }
QFrame#workspaceShell { background: #101416; border: none; border-radius: 0; }
QFrame#sidebar { background: #13181b; border: none; border-right: 1px solid #283034; border-radius: 0; }
QFrame#header { background: #101416; border: none; border-bottom: 1px solid #283034; border-radius: 0; min-height: 58px; max-height: 64px; }
QFrame#hero { background: #101416; border: none; border-radius: 0; }
QFrame#orbPresentation { background: #101416; border: none; }
QFrame#companionSelectorPill { background: #1b2226; border: 1px solid #303b40; border-radius: 18px; }
QLabel#companionSelectorLabel { color: #7f9199; font-size: 10px; padding: 6px; }
QPushButton#companionSelectorBtn { color: #a4b2b8; background: transparent; border: none; border-radius: 12px; padding: 7px 15px; }
QPushButton#companionSelectorBtn:checked { background: #35434a; color: #fff; border: none; }
QLabel#studioTitle { font-size: 43px; font-weight: 600; color: #f0f2ef; padding-bottom: 18px; }
QLabel#studioSubtitle { color: #a9b6bc; font-size: 16px; font-weight: 500; }
QLabel#heroDescription { color: #82959e; font-size: 14px; line-height: 1.5; padding-top: 8px; padding-bottom: 20px; }
QLabel#heroState { color: #8dbfb9; font-size: 11px; letter-spacing: 1px; padding-top: 12px; }
QLabel#heroMessage { color: #acb6ba; font-size: 12px; padding-bottom: 16px; }
QPushButton#primary, QPushButton#sendButton { background: #deebe6; color: #122721; border: 1px solid #deebe6; border-radius: 9px; padding: 14px 21px; font-weight: 600; }
QPushButton#primary:hover, QPushButton#sendButton:hover { background: #f1faf6; }
QPushButton#primary:disabled, QPushButton#sendButton:disabled { background: #293333; color: #738380; border-color: #293333; }
QPushButton#secondaryAction { color: #bfcbcc; background: transparent; border: 1px solid #354146; border-radius: 9px; padding: 14px 18px; }
QFrame#composer { background: #1a2226; border: 1px solid #38464c; border-radius: 14px; margin: 0 22px 12px 22px; }
QLineEdit#heroInput { background: transparent; color: #e7eceb; border: none; font-size: 15px; min-height: 40px; }
QLabel#composerHint { color: #7e919a; font-size: 11px; }
QLabel#composerArrow { color: #a9c6c0; font-size: 23px; padding: 0 12px; }
QLabel#replyPreview { background: #151d20; color: #bdc9ce; border: none; border-left: 2px solid #90bbb0; padding: 12px 18px; margin: 0 22px 6px 22px; }
QFrame#trustCluster { background: transparent; border: none; }
QLabel#statusChip { background: transparent; border: none; color: #91a2a9; font-size: 10px; }
QLabel#brand { color: #eef3ef; font-size: 19px; letter-spacing: 3px; }
QFrame#card { background: #192024; border: 1px solid #2b363c; border-radius: 12px; }
QLabel#pageTitle { color: #eef3ef; font-size: 27px; font-weight: 600; }
QLabel#subtitle { color: #8ea0a9; }
QLineEdit, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QComboBox { background: #141b1f; color: #dce4e4; border: 1px solid #334047; border-radius: 8px; selection-background-color: #344e53; }
QHeaderView::section { background: #202a2f; color: #b9c8cc; border: none; padding: 10px; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus { border: 1px solid #99c4ba; }
'''

RELEASE_STYLE += r'''
QPushButton#nav { background: transparent; color: #95a3aa; border: none; border-radius: 8px; padding: 14px 12px 14px 42px; text-align: left; min-height: 24px; }
QPushButton#nav:checked { background: #263437; color: #eff4f1; border: none; }
QPushButton#nav:hover { background: #20292e; color: #eff4f1; }
QPushButton#primary, QPushButton#secondaryAction, QPushButton#sendButton { min-height: 20px; }
QLabel#studioTitle { font-size: 46px; }
'''

# Conversation edition. Dark immersive companion mode remains separate.
RELEASE_STYLE += r'''
QWidget { color: #303238; font-family: "Segoe UI", Arial, sans-serif; font-size: 13px; }
QMainWindow, QWidget#workspace, QWidget#homeCanvas { background: #ffffff; }
QFrame#workspaceShell { background: #ffffff; }
QFrame#sidebar { background: #f7f8fa; border-right: 1px solid #eceef0; }
QFrame#header { background: #ffffff; border-bottom: 1px solid #f0f1f3; }
QLabel#brand { color: #272b31; font-size: 18px; }
QPushButton#nav { color: #555b63; background: transparent; font-weight: 500; }
QPushButton#nav:checked { background: #e8ebef; color: #202124; }
QPushButton#nav:hover { background: #edf0f3; color: #202124; }
QLabel#state { color: #626c72; font-size: 11px; }
QLabel#muted, QLabel#subtitle, QLabel#statusChip { color: #737b84; }
QLabel#homeSection { color: #5f666e; font-size: 15px; }
QLabel#welcomeTitle { color: #272b31; font-size: 30px; font-weight: 500; padding: 8px; }
QLabel#homeStatus { color: #838a91; font-size: 11px; padding: 4px; }
QPushButton#quietButton, QPushButton#voiceStart { background: transparent; border: 1px solid #dfe3e7; border-radius: 18px; color: #454c53; padding: 8px 17px; font-weight: 500; min-height: 18px; }
QPushButton#quietButton:hover, QPushButton#voiceStart:hover { background: #f4f6f8; }
QPushButton#suggestion { background: #ffffff; border: 1px solid #e3e6e9; border-radius: 16px; color: #6a7179; font-size: 12px; padding: 7px 14px; }
QPushButton#suggestion:hover { background: #f7f8fa; border-color: #bec5cc; }
QFrame#composer { background: #f7f8fa; border: 1px solid #e0e4e8; border-radius: 22px; margin: 0; min-height: 68px; }
QLineEdit#heroInput, QLineEdit#heroInput:focus { background: transparent; color: #252a31; font-size: 15px; border: none; padding: 10px; }
QPushButton#sendButton { background: #292e34; color: #fff; border: none; border-radius: 20px; min-width: 22px; max-width: 22px; min-height: 22px; padding: 9px; font-size: 19px; }
QPushButton#sendButton:hover { background: #49515a; }
QTextBrowser#chatHistory { background: #ffffff; border: none; padding: 18px 12px; selection-background-color: #d9e8fc; }
QLabel#pageTitle { color: #262b31; }
QFrame#card { background: #ffffff; border: 1px solid #e2e6e9; border-radius: 12px; }
QLineEdit, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QComboBox, QSpinBox, QDoubleSpinBox, QTreeWidget { background: #ffffff; color: #30363d; border: 1px solid #dfe4e8; selection-background-color: #e4ecf5; selection-color: #202124; }
QHeaderView::section { background: #f6f8fa; color: #68717a; border: none; padding: 10px; }
QPushButton { background: #f7f8fa; color: #40474e; border: 1px solid #dfe4e8; border-radius: 8px; padding: 8px 14px; }
QPushButton:disabled { color: #a5aab0; background: #f1f3f5; border-color: #e6e9ec; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus { border: 1px solid #7099bc; }
QScrollBar:vertical { background: transparent; width: 7px; }
QScrollBar::handle:vertical { background: #c7cdd3; border-radius: 3px; }
QToolTip { color: #30363d; background: #ffffff; border: 1px solid #dfe4e8; }
QFrame#hero, QFrame#orbPresentation { background: #101416; }
'''
