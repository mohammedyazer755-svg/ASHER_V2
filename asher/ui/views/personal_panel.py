"""Small local review surface within Memory; uses existing request/approval dispatch."""
from __future__ import annotations
import json
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QComboBox,QPushButton,QPlainTextEdit,QFrame


class PersonalLearningPanel(QWidget):
    def __init__(self,window,parent=None):
        super().__init__(parent);self.window=window;self._busy=False;self._notification_busy=False
        layout=QVBoxLayout(self)
        self.status=QLabel('Local personal profile and experience review. Training remains disabled.')
        self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();self.field=QComboBox();self.field.addItems(['name','response_style','language','default_project','pronunciation'])
        self.field.setAccessibleName('Personal profile field');row.addWidget(self.field)
        self.value=QLineEdit();self.value.setPlaceholderText('Value; style: concise, detailed, direct, warm, balanced')
        self.value.setAccessibleName('Personal profile value');row.addWidget(self.value)
        self.button(row,'Review profile change',lambda:self.submit('set my profile '+self.field.currentText()+' to '+self.value.text()))
        self.button(row,'Delete field',lambda:self.submit('delete my profile '+self.field.currentText()))
        layout.addLayout(row)
        for actions in [
            [('Enable experience capture','experience learning on'),('Disable capture','experience learning off'),('Refresh',None)],
            [('Enable semantic recall','semantic memory on'),('Index memories locally','index my memories'),('Disable semantic recall','semantic memory off')],
            [('Export reviewed pairs','export learning dataset'),('Runtime health','check asher health'),('Repair local runtime','repair local runtime')]]:
            row=QHBoxLayout()
            for label,command in actions:self.button(row,label,lambda cmd=command:self.submit(cmd) if cmd else self.refresh())
            layout.addLayout(row)
        row=QHBoxLayout();self.identity=QLineEdit();self.identity.setPlaceholderText('Experience ID from review below')
        self.identity.setAccessibleName('Experience ID');row.addWidget(self.identity)
        self.button(row,'Approve example',lambda:self.submit('approve learning '+self.identity.text()))
        self.button(row,'Reject example',lambda:self.submit('reject learning '+self.identity.text()))
        self.button(row,'Delete example',lambda:self.submit('delete learning '+self.identity.text()))
        layout.addLayout(row)
        self.correction=QLineEdit();self.correction.setPlaceholderText('Your preferred answer, if correcting an example')
        self.correction.setAccessibleName('Preferred answer correction');layout.addWidget(self.correction)
        row=QHBoxLayout();self.button(row,'Review correction',lambda:self.submit('correct learning '+self.identity.text()+': '+self.correction.text()))
        layout.addLayout(row)
        self.memory_key=QLineEdit();self.memory_key.setPlaceholderText('Memory key for an approved corrected example')
        self.memory_key.setAccessibleName('Approved example memory key');layout.addWidget(self.memory_key)
        row=QHBoxLayout();self.button(row,'Review saving as memory',lambda:self.submit('remember learning '+self.identity.text()+' as '+self.memory_key.text()))
        layout.addLayout(row)
        self.data=QPlainTextEdit();self.data.setReadOnly(True);self.data.setMinimumHeight(220)
        self.data.setAccessibleName('Local personal data and pending experience reviews');layout.addWidget(self.data)
        self.command=QLineEdit();self.command.setAccessibleName('Personal workflow or notification command')
        self.command.setPlaceholderText('save routine desk: open Visual Studio Code; what time is it  /  daily briefing at 09:00')
        layout.addWidget(self.command);row=QHBoxLayout();self.button(row,'Review workflow or schedule',lambda:self.submit(self.command.text()))
        layout.addLayout(row)
        row=QHBoxLayout();self.windows=QComboBox();self.windows.setAccessibleName('Selected window for local analysis');row.addWidget(self.windows)
        self.button(row,'List windows',self.list_windows);layout.addLayout(row)
        self.question=QLineEdit();self.question.setPlaceholderText('Question about the selected non-sensitive window')
        self.question.setAccessibleName('Local screen analysis question');layout.addWidget(self.question)
        row=QHBoxLayout();self.button(row,'Review local screen analysis',lambda:self.submit(
            'look at window '+str(self.windows.currentData() or 0)+': '+self.question.text()))
        layout.addLayout(row)
        self.timer=QTimer(self);self.timer.setInterval(30000);self.timer.timeout.connect(self.notifications);self.timer.start()

    def button(self,row,text,callback):
        button=QPushButton(text);button.clicked.connect(callback);row.addWidget(button);return button

    def submit(self,command):
        if command and hasattr(self.window,'submit_text_from'):self.window.submit_text_from(command)

    def refresh(self):
        getter=getattr(self.window.controller,'personal_snapshot',None)
        if not callable(getter):
            self.status.setText('Personal learning is unavailable in this preview controller.');self.setEnabled(False);return
        if self._busy:return
        self._busy=True
        def show(data):
            self.status.setText(f"Project: {data['project'] or 'global'} | capture: {data['journal']} | semantic recall: {data['semantic']} | training: disabled")
            if data.get('capture_paused_reason'):self.status.setText(self.status.text()+' | '+data['capture_paused_reason'])
            self.data.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        self.window._run(getter,on_result=show,on_finished=lambda:setattr(self,'_busy',False))

    def notifications(self):
        getter=getattr(self.window.controller,'personal_notifications',None)
        if not callable(getter) or self._notification_busy or not self.window.isVisible():return
        status=self.window.controller.status()
        if status.emergency_stopped:return
        self._notification_busy=True
        def show(items):
            if not self.window.isVisible() or not items:return
            # Revalidate session/desktop before displaying text; never steal focus.
            try:self.window.controller.personal_snapshot()
            except PermissionError:return
            self.window.header_message.setTextFormat(Qt.TextFormat.PlainText)
            self.window.header_message.setText(' | '.join(items));self.window.header_message.setVisible(True)
            # A workspace-only header is hidden during the default immersive mode.
            # Keep the same passive reminder visible above either presentation.
            banner=getattr(self.window,'_personal_notification_banner',None)
            if banner is None:
                banner=QLabel(self.window);banner.setTextFormat(Qt.TextFormat.PlainText)
                banner.setWordWrap(True);banner.setMargin(14);banner.setAutoFillBackground(True)
                banner.setFrameShape(QFrame.Shape.StyledPanel)
                banner.setAccessibleName('Local personal reminder')
                banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
                self.window._personal_notification_banner=banner
            banner.setMaximumWidth(max(120,min(440,self.window.width()-40)))
            banner.setText(' | '.join(items));banner.adjustSize()
            banner.move(max(10,self.window.width()-banner.width()-20),20)
            banner.show();banner.raise_();QTimer.singleShot(12000,banner.hide)
        self.window._run(getter,on_result=show,on_finished=lambda:setattr(self,'_notification_busy',False))

    def list_windows(self):
        getter=getattr(self.window.controller,'personal_windows',None)
        if not callable(getter):return
        def show(rows):
            self.windows.clear()
            for handle,title in rows:self.windows.addItem(title,handle)
        self.window._run(getter,on_result=show)
