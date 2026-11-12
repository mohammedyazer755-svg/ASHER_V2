"""Local native owner controls. No secrets in WebChannel, chat or logs."""
import json

from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QComboBox, QMessageBox
from PySide6.QtCore import Qt


def show_phone_controls(adapter, parent=None):
    service = adapter.companion.phone_companion
    session = adapter._owner_session
    dialog = QDialog(parent)
    dialog.setWindowTitle('Phone companion — status-only preview')
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel('No network listener is running. A reviewed TLS adapter and Android device validation are still required.'))
    state, devices = QLabel(), QComboBox()
    layout.addWidget(state)
    layout.addWidget(devices)
    invitation = QLabel('Pairing material appears here only after local approval and device authentication.')
    invitation.setWordWrap(True)
    invitation.setTextFormat(Qt.TextFormat.PlainText)
    layout.addWidget(invitation)
    def refresh():
        devices.clear()
        try:
            rows = service.devices(session)
            state.setText(('Enabled' if service.enabled else 'Disabled') + (' · dry run' if adapter.companion.config.dry_run else ''))
            for row in rows:
                devices.addItem(row['device_id'] + (' (revoked)' if row['revoked'] else ''), row['device_id'])
        except PermissionError:
            state.setText('Fresh local owner authentication required')
    def perform(operation):
        if QMessageBox.question(dialog, 'Confirm local operation', operation + ' for the status-only phone companion?') != QMessageBox.StandardButton.Yes:
            return
        try:
            if operation == 'Pair':
                item = service.invite(session, confirmed=True)
                invitation.setText('Expires in 60 seconds. Compare on both devices.\nCode: ' + item.code + '\nInvitation: ' + json.dumps(item.payload))
            elif operation == 'Revoke':
                device = devices.currentData()
                if not device: raise ValueError('No selected device')
                service.revoke(session, device, confirmed=True)
                invitation.clear()
            else:
                changed = service.configure(session, enabled=operation == 'Enable', confirmed=True)
                invitation.setText('Setting updated.' if changed else 'Dry run: no companion settings changed.')
            refresh()
        except Exception:
            QMessageBox.warning(dialog, 'Operation blocked', 'Operation unavailable or not approved. No credentials or pairing material were logged.')
    for name in ('Enable', 'Pair', 'Revoke', 'Disable'):
        button = QPushButton(name)
        button.clicked.connect(lambda checked=False, action=name: perform(action))
        layout.addWidget(button)
    refresh()
    dialog.finished.connect(lambda _: invitation.clear())
    dialog.exec()
