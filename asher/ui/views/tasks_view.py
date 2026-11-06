"""Durable task history. No raw goals, arguments or credentials in the table."""
from PySide6.QtCore import Signal, Qt, QTimer
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QHBoxLayout, QLabel
from .base_page import _Page


class TasksPage(_Page):
    changed = Signal()

    def __init__(self, window):
        super().__init__('Tasks', 'Saved progress survives restart. Uncertain effects require review before any replay.')
        self.window = window
        _, layout = self.add_card('Durable task status')
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['Task', 'Tools', 'Status', 'Recorded steps'])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column in (0, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table)
        self.note = QLabel('Recovery requires the original plan and fresh authorization. Unknown actions are never replayed automatically.')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        actions = QHBoxLayout()
        for label, method in [('Pause active', 'pause_task'), ('Resume active', 'resume_task')]:
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, name=method: self.invoke(name))
            actions.addWidget(button)
        cancel = QPushButton('Cancel selected')
        cancel.clicked.connect(self.cancel_selected)
        actions.addWidget(cancel)
        layout.addLayout(actions)
        self.changed.connect(self.refresh)
        companion = getattr(window.controller, 'companion', None)
        self._unsubscribe = companion.jobs.subscribe(lambda _: self.changed.emit()) if companion else lambda: None
        self.destroyed.connect(lambda: self._unsubscribe())
        # Fallback for another process updating the same local journal.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.refresh()

    def refresh(self):
        getter = getattr(self.window.controller, 'task_records', None)
        try:
            records = getter() if getter else ()
        except PermissionError:
            records = ()
            self.note.setText('Authenticate again to view task history.')
        selected = self.table.item(self.table.currentRow(), 0)
        identity = selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.table.setRowCount(len(records))
        for row, job in enumerate(records):
            status = {'unknown_reconcile': 'Needs reconciliation', 'ready_to_resume': 'Ready to resume'}.get(
                job['status'], job['status'].replace('_', ' '))
            values = [job['job_id'][:12], ', '.join(s['tool'] for s in job['steps']),
                      status, f"{job['next_index']}/{len(job['steps'])}"]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
            self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, job['job_id'])
            if job['job_id'] == identity:
                self.table.selectRow(row)

    def invoke(self, method, *args):
        callback = getattr(self.window.controller, method, None)
        if callback:
            self.window._run(lambda: callback(*args), on_result=lambda result: self.show_result(result))

    def show_result(self, result):
        message = getattr(result, 'text', None)
        if message:
            self.note.setText(message)
        self.refresh()

    def cancel_selected(self):
        item = self.table.item(self.table.currentRow(), 0)
        if item:
            self.invoke('cancel_saved_task', item.data(Qt.ItemDataRole.UserRole))
