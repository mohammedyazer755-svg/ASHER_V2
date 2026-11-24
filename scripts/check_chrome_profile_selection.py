"""Owner-operated local profile test. Names stay in the local window, not logs."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def run():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel,QListWidget,QPushButton,QCheckBox
    from asher.agent.controller import CompanionController
    from asher.config import AsherConfig
    from asher.types import ActionOutcome
    report={'source':'owner_operated_local_chrome_profile_test','owner_selected':False,
        'labels_saved':False,'emails_saved':False,'microphone_opened':False,'cloud_used':False,
        'owner_confirmed_correct_profile':False,'backend_outcome':None,'passed':False}
    with tempfile.TemporaryDirectory(prefix='asher-profile-owner-check-') as root:
        c=CompanionController(replace(AsherConfig.load(root),dry_run=False,allow_cloud_reasoning=False,reasoning_mode='offline_only'))
        c.planner.openai=c.planner.ollama=None
        app=QApplication.instance() or QApplication([])
        monitor=c.start_session_monitor()
        if not monitor.registered or c.desktop_blocked:
            c.close();report['not_run_reason']='local_unlocked_session_monitor_unavailable';return report
        window=QWidget();window.setWindowTitle('ASHER — local Chrome profile acceptance')
        layout=QVBoxLayout(window)
        label=QLabel('This test reads existing profile labels locally and opens a blank Chrome window.\nNo cookies, passwords, screenshots, messages or cloud calls. Choose the profile yourself here.')
        layout.addWidget(label);choices=QListWidget();layout.addWidget(choices)
        load=QPushButton('Load my existing Chrome profiles');layout.addWidget(load)
        launch=QPushButton('Open the selected profile');launch.setEnabled(False);layout.addWidget(launch)
        correct=QCheckBox('I checked Chrome and it is the profile/account I selected');correct.setEnabled(False);layout.addWidget(correct)
        finish=QPushButton('Record result and close');layout.addWidget(finish)
        executor=ThreadPoolExecutor(max_workers=1);pending=None;session=None;rows=[];operation=''

        def submit(command,kind):
            nonlocal pending,session,operation
            if c.desktop_blocked:return
            if session is None:session=c.create_owner_session()
            operation=kind;load.setEnabled(False);launch.setEnabled(False)
            pending=executor.submit(c.handle_text,command,session)
            label.setText('Working through the existing controller and policy. Profile labels stay in this local window.')

        def choose():
            index=choices.currentRow()
            if 0<=index<len(rows):
                report['owner_selected']=True
                submit(rows[index]['directory'],'launch')

        def poll():
            nonlocal pending,rows
            if pending is None or not pending.done():return
            try:
                reply=pending.result()
                if operation=='list':
                    rows=next((e.data['profiles'] for u in reply.updates if u.result
                        for e in u.result.evidence if e.kind=='chrome_profiles'),[])
                    choices.clear()
                    for row in rows:choices.addItem(row['name']+' ('+row['directory']+')')
                    launch.setEnabled(bool(rows))
                    label.setText('Select an existing profile and click Open. Nothing is opened automatically.' if rows else 'No profiles were available; this test cannot continue.')
                else:
                    report['backend_outcome']=reply.outcome.value if reply.outcome else None
                    report['native_avatar_verified']=reply.outcome is ActionOutcome.VERIFIED
                    report['window_observed']=any(e.data.get('window_handle') for u in reply.updates if u.result
                        for e in u.result.evidence if e.kind=='chrome_profile_dispatch')
                    correct.setEnabled(report['window_observed'])
                    label.setText('Check Chrome’s profile/avatar locally. Tick the box only if it is the account you selected.\nBackend status: '+str(report['backend_outcome']))
            except Exception as error:
                report['failure_type']=type(error).__name__;label.setText('The local check could not complete. No credential or profile label was logged.')
            pending=None

        def close_result():
            report['owner_confirmed_correct_profile']=correct.isEnabled() and correct.isChecked()
            report['passed']=bool(report['owner_selected'] and report.get('window_observed') and report['owner_confirmed_correct_profile'])
            window.close()

        load.clicked.connect(lambda:submit('show chrome profiles','list'));launch.clicked.connect(choose);finish.clicked.connect(close_result)
        timer=QTimer();timer.timeout.connect(poll);timer.start(100)
        # Do not wait indefinitely for a physical selection.
        QTimer.singleShot(180000,window.close)
        window.resize(640,380);window.show();app.exec()
        timer.stop();c.close();executor.shutdown(wait=False,cancel_futures=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not args.run:parser.error('Use --run only for an owner-operated local desktop test.')
    if args.output.exists():parser.error('Choose a new report path.')
    report=run();args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2));print(json.dumps(report))
    raise SystemExit(0 if report['passed'] else 1)
