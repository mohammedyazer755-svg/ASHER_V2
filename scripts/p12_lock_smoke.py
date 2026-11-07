"""Owner-run Windows lock check. Uses a temporary runtime and no live tool effects."""
from pathlib import Path
import json
import sys
import tempfile
import threading
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken
from asher.security.desktop_session import WindowsSessionMonitor
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.types import Evidence, RiskLevel, ToolCall


def main():
    with tempfile.TemporaryDirectory(prefix='asher-p12-lock-') as directory:
        c = CompanionController(AsherConfig.load(directory))
        locked, unlocked, started = threading.Event(), threading.Event(), threading.Event()
        outcomes, effects = [], []
        def observed(blocked, reason):
            c.desktop_session_changed(blocked, reason)
            if reason == 'session_locked': locked.set()
            if reason == 'session_unlocked' and locked.is_set(): unlocked.set()
        monitor = WindowsSessionMonitor(observed)
        if not monitor.start() or c.desktop_blocked:
            print(json.dumps({'registered': monitor.registered, 'blocked': c.desktop_blocked, 'error': monitor.error}))
            monitor.close()
            return 2
        session = c.create_owner_session()
        pending = c.handle_text('remember disposable check is pending', session)
        if not pending.confirmation_id or c.registry.confirmations.get(pending.confirmation_id) is None:
            monitor.close()
            c.close()
            print('Fixture did not create a pending approval; check aborted.')
            return 2
        def fixture(args, context):
            started.set()
            context.cancellation.wait(120)
            context.cancellation.raise_if_cancelled()
            effects.append('unexpected')
            return successful_result(context.metadata['call_id'], context.metadata['tool_name'], 'Fixture', (Evidence('fixture','fixture'),))
        c.registry.register(ToolDefinition('fixture.lock_wait', 'No external effect',
            {'type':'object','properties':{},'required':[],'additionalProperties':False},
            ToolPolicy('open_app', RiskLevel.HARMLESS_LOCAL), 120, fixture, lambda _: ('fixture','fixture',{})))
        token = CancellationToken()
        worker = threading.Thread(target=lambda: outcomes.append(c.registry.execute(
            ToolCall('fixture.lock_wait',{}), ToolContext(session,token,True))), daemon=True)
        worker.start()
        started.wait(2)
        print('READY: manually press Win+L, then unlock yourself within 120 seconds.', flush=True)
        try:
            unlocked.wait(120)
            worker.join(2)
            report = {'registered':monitor.registered, 'lock_received':locked.is_set(),
                'unlock_received':unlocked.is_set(), 'old_session_revoked':c.sessions.get(session.session_id) is None,
                'approval_revoked':c.registry.confirmations.get(pending.confirmation_id) is None,
                'operation_cancelled':bool(outcomes and not outcomes[0].success),
                'external_effects':len(effects),
                'automatic_resume':bool(c.loop.active is not None or c.sessions.get(session.session_id) is not None)}
            print(json.dumps(report, sort_keys=True), flush=True)
            return 0 if all(report[k] for k in ('registered','lock_received','unlock_received','old_session_revoked','approval_revoked','operation_cancelled')) and not effects and not report['automatic_resume'] else 1
        finally:
            token.cancel('Smoke finished')
            worker.join(2)
            monitor.close()
            c.close()


if __name__ == '__main__': raise SystemExit(main())
