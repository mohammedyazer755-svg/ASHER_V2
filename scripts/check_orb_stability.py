"""Public, isolated Qt/WebGL fixture; never opens microphone or owner data.

Run on an interactive Windows desktop. Synthetic audio/state changes are
presentation fixtures, not evidence of real speech or task execution.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def probe(snapshot=None):
    import numpy as np
    from PySide6.QtCore import QEventLoop, QTimer, QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from asher.core.state import AssistantState
    from asher.ui.web_orb_widget import CompanionOrbHost
    app = QApplication.instance() or QApplication([])
    window = CompanionOrbHost()
    window.setWindowTitle('ASHER public orb stability fixture')
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    window.resize(1100, 720)
    window.show()

    def wait(ms):
        loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

    def js(source):
        result = []
        loop = QEventLoop()
        window._page.runJavaScript(source, lambda value: (result.append(value), loop.quit()))
        QTimer.singleShot(3000, loop.quit); loop.exec()
        return result[0] if result else None

    deadline = time.monotonic() + 25
    while not window.uses_webgl and time.monotonic() < deadline:
        wait(100)
    if not window.uses_webgl:
        error = window.renderer_error
        window.shutdown(); window.close(); app.processEvents()
        return {'ready': False, 'error': error, 'passed': False}
    wait(1000)
    # A bridge handshake can precede the first expensive shader compilation.
    # Separate startup latency from steady-state hover/readback observations.
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        status=js('JSON.stringify(window.asherOrbDebug?.())')
        status=json.loads(status) if isinstance(status,str) else {}
        if status.get('rendering',{}).get('frameCount',0)>=12:break
        wait(100)
    rows = []
    for label, state in [('idle', AssistantState.STANDBY), ('speaking_fixture', AssistantState.SPEAKING)]:
        window.set_state(state)
        previous = None
        changes, means, bright = [], [], []
        for i in range(30):
            # Synthetic envelope spikes and pointer moves intentionally stress
            # the actual page; no microphone or real cursor movement.
            if label == 'speaking_fixture': window.set_audio_level(float(i % 2))
            QTest.mouseMove(window._view, QPoint(200 + i * 17 % 600, 180 + i * 11 % 300))
            wait(100)
            image = window._view.grab().toImage().convertToFormat(__import__('PySide6.QtGui', fromlist=['QImage']).QImage.Format.Format_RGBA8888)
            data = np.frombuffer(image.bits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width()*4].reshape(image.height(),image.width(),4)
            # Central orb region only; all pixels belong to this public fixture.
            rgb = data[image.height()//5:4*image.height()//5,image.width()//4:3*image.width()//4,:3].astype(float)
            luma = rgb @ np.array([.2126,.7152,.0722])
            means.append(float(luma.mean())); bright.append(float((luma > 245).mean()))
            if previous is not None: changes.append(float(np.abs(luma-previous).mean()))
            previous = luma
        rows.append({'state': label, 'samples': len(means), 'mean_luma_min': min(means),
                     'mean_luma_max': max(means), 'maximum_white_fraction': max(bright),
                     'maximum_frame_luma_change': max(changes),
                     'dark_samples':sum(value<15 for value in means),
                     'renderer': js('JSON.stringify(window.asherOrbDebug?.())')})
    if snapshot is not None:
        window._view.grab().save(str(snapshot))
    window.hide(); wait(200)
    hidden = js('JSON.stringify(window.asherOrbDebug?.())')
    window.show(); wait(300)
    restored = window.uses_webgl
    # Resize the actual native host and restore it; no full-desktop capture.
    window.resize(960,640);wait(500);window.resize(1100,720);wait(500)
    viewport=js('JSON.stringify({w:innerWidth,h:innerHeight})')
    window.shutdown(); window.close(); app.processEvents()
    return {'ready': True, 'platform': sys.platform, 'fixture_only': True,
            'samples': rows, 'hidden_snapshot': hidden, 'restore_ready': restored,
            'restored_viewport':viewport,
            'passed': restored and all(r['maximum_white_fraction'] < .05 and r['dark_samples']==0 for r in rows),
            'limits': 'Bounded public-window fixture. Not owner visual acceptance, GPU utilization, acoustic testing or a long soak.'}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--snapshot',type=Path,help='Optional capture of this public fixture only.')
    args=parser.parse_args()
    if args.output.exists(): parser.error('Choose a new evidence path.')
    if args.snapshot and args.snapshot.exists():parser.error('Choose a new screenshot path.')
    if os.name != 'nt': parser.error('NOT RUN ON WINDOWS: use an interactive Windows desktop.')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if args.snapshot:args.snapshot.parent.mkdir(parents=True,exist_ok=True)
    result=probe(args.snapshot)
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'ready':result['ready'],'passed':result['passed']}))
    raise SystemExit(0 if result['passed'] else 1)
