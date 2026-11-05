"""Explicit native BACKEND qualification on an owned disposable WPF application.

This is not a Windows Hello/controller acceptance test. It does not register a
weaker tool, fabricate approval or change production policy. Only the unique
window in the newly launched demo process is eligible. No arbitrary target args.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.core.cancellation import CancellationToken
from asher.tools.uia import UIAError, UIAProfile, WorkerClient
from asher.tools.windows import request_window_close, window_process_id


def rectangle(handle):
    import ctypes
    from ctypes import wintypes
    rect = wintypes.RECT()
    function = ctypes.windll.user32.GetWindowRect
    function.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    function.restype = wintypes.BOOL
    if not function(handle, ctypes.byref(rect)):
        raise UIAError('demo_bounds_unavailable')
    return [rect.left, rect.top, rect.right, rect.bottom]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Open and interact with disposable native demo windows.')
    args = parser.parse_args()
    if not args.run or os.name != 'nt':
        parser.error('Requires Windows and explicit --run')
    root = Path(__file__).resolve().parents[1]
    output = root / 'logs' / 'p04' / ('live-' + uuid4().hex[:10])
    output.mkdir(parents=True)
    executable = str(Path(os.environ['SystemRoot']) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe')
    client, token = WorkerClient(), CancellationToken()
    records = []
    for case, scale, extra in [('movement', 1.0, []), ('scaled_layout', 1.5, []),
                                ('ambiguous_control', 1.0, ['-Duplicate']), ('disabled_control', 1.0, ['-Disabled'])]:
        title = 'ASHER P04 Demo ' + uuid4().hex
        profile = UIAProfile('owned-demo', executable, title, ('demo.enabled',))
        process = subprocess.Popen([executable, '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass', '-File',
                                    str(root / 'scripts' / 'p04_uia_demo.ps1'), '-Title', title,
                                    '-Scale', str(scale), *extra],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        record = {'case': case, 'scale': scale, 'passed': False}
        window = None
        try:
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                observed = client.request('windows', profile, {}, token)['windows']
                if observed:
                    if len(observed) != 1 or observed[0]['pid'] != process.pid:
                        raise UIAError('unexpected_demo_identity')
                    window = observed[0]
                    break
                if process.poll() is not None:
                    raise UIAError('demo_start_failed')
                time.sleep(.1)
            if window is None:
                raise UIAError('demo_start_timeout')
            selection = {'automation_id': 'demo.enabled', 'role': 'CheckBox', 'checked': True}
            if case in {'ambiguous_control', 'disabled_control'}:
                try:
                    client.request('toggle', profile, selection, token)
                except UIAError as error:
                    record['error'] = error.code
                    record['passed'] = error.code == ('ambiguous_target' if case == 'ambiguous_control' else 'disabled_control')
            else:
                snapshots = []
                before_bounds = rectangle(window['handle'])
                for checked in (True, False):
                    selection['checked'] = checked
                    receipt = client.request('toggle', profile, selection, token)
                    post = client.request('observe', profile, selection, token, receipt['identity'])
                    if post['identity']['window']['pid'] != process.pid or post['state'] != int(checked):
                        raise UIAError('postcondition_not_observed')
                    snapshots.append({'before': receipt['before'], 'observed': post['state'],
                                      'identity': post['identity'], 'source': 'windows.uia.independent_toggle_state'})
                after_bounds = rectangle(window['handle'])
                if before_bounds[:2] == after_bounds[:2]:
                    raise UIAError('movement_not_observed')
                record.update(passed=True, observations=snapshots, before_bounds=before_bounds, after_bounds=after_bounds)
        except UIAError as error:
            record['error'] = error.code
        finally:
            if window:
                # Only this owned disposable PID/handle, no unrelated app close.
                try:
                    current = client.request('windows', profile, {}, token)['windows']
                    if window in current and window_process_id(window['handle']) == process.pid:
                        request_window_close(window['handle'])
                except UIAError:
                    record['cleanup'] = 'Guard blocked close; demo will self-close'
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # The demo self-closes at 60 seconds; never terminate the app.
                record['cleanup'] = 'Waiting for demo self-close timer'
        records.append(record)
        print(json.dumps(record), flush=True)
    report = {'kind': 'native_backend_only', 'observed_at': datetime.now(timezone.utc).isoformat(),
              'cases': records, 'actual_windows_dpi_change': 'NOT RUN; 1.5x WPF layout is not an OS DPI change',
              'secure_desktop_live': 'NOT RUN; deterministic denial fixtures only',
              'windows_hello': 'NOT RUN by this backend harness'}
    (output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Report: ' + str(output / 'report.json'), flush=True)
    return 0 if all(record['passed'] for record in records) else 1


if __name__ == '__main__':
    raise SystemExit(main())
