"""Narrow, opt-in semantic UIA tools. No coordinates, text entry or implicit fallback."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from asher.core.cancellation import CancellationToken
from asher.security.policy import ToolPolicy
from asher.tools.computer import _failure
from asher.tools.registry import ToolDefinition, successful_result
from asher.types import Evidence, EvidenceGrade, RiskLevel, VerificationResult


class UIAError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class UIAProfile:
    key: str
    executable: str
    title: str
    automation_ids: tuple[str, ...]

    def __post_init__(self):
        if not self.key or len(self.key) > 80 or not self.title or len(self.title) > 200:
            raise ValueError('Invalid UIA profile identity')
        if not Path(self.executable).is_absolute() or not self.automation_ids or len(self.automation_ids) > 32:
            raise ValueError('UIA profiles require an absolute executable and 1-32 control IDs')
        if any(not isinstance(v, str) or not v or len(v) > 200 for v in self.automation_ids):
            raise ValueError('Invalid UIA control IDs')


def load_profiles(path):
    """Local owner configuration, loaded once. Never supplied by tool arguments."""
    if not path:
        return ()
    with Path(path).open(encoding='utf-8') as stream:
        raw = stream.read(32769)
    if len(raw) > 32768:
        raise ValueError('UIA profile file exceeds limit')
    data = json.loads(raw)
    if not isinstance(data, list) or len(data) > 16:
        raise ValueError('Expected at most 16 UIA profiles')
    profiles = []
    for item in data:
        if not isinstance(item, dict) or set(item) != {'key', 'executable', 'title', 'automation_ids'}:
            raise ValueError('Invalid UIA profile fields')
        if not all(isinstance(item[k], str) for k in ('key', 'executable', 'title')) or not isinstance(item['automation_ids'], list):
            raise ValueError('Invalid UIA profile types')
        profiles.append(UIAProfile(**{**item, 'automation_ids': tuple(item['automation_ids'])}))
    if len({p.key for p in profiles}) != len(profiles):
        raise ValueError('Duplicate UIA profile key')
    return tuple(profiles)


class UIAEngine:
    """Fixtureable observe/resolve/ready/recheck/act state machine.

    The native backend checks desktop, integrity, process lifetime and exact
    executable/title before tree access and immediately before Toggle().
    """
    def __init__(self, backend, token=None, ready_seconds=1.0):
        self.backend = backend
        self.token = token or CancellationToken()
        self.ready_seconds = ready_seconds

    def execute(self, operation, profile, arguments, expected=None):
        self.token.raise_if_cancelled()
        self.backend.desktop_guard()
        windows = self.backend.windows(profile)
        if operation == 'windows':
            return {'windows': windows}
        if not windows:
            raise UIAError('target_not_found')
        if len(windows) != 1:
            raise UIAError('ambiguous_target')
        window = windows[0]
        self.backend.guard(window, profile, foreground=False)
        controls = self.backend.controls(window, profile)
        if operation == 'inspect':
            return {'window': window, 'controls': controls}
        if operation not in {'toggle', 'observe'}:
            raise UIAError('unsupported')
        if not arguments.get('automation_id') and not arguments.get('name'):
            raise UIAError('invalid_selector')
        deadline = time.monotonic() + self.ready_seconds
        while True:
            self.token.raise_if_cancelled()
            matches = [c for c in controls if all(not arguments.get(k) or c[k] == arguments[k]
                       for k in ('automation_id', 'name', 'role'))]
            if len(matches) > 1:
                raise UIAError('ambiguous_target')
            if matches and matches[0]['enabled'] and matches[0]['visible']:
                control = matches[0]
                break
            if time.monotonic() >= deadline:
                raise UIAError('disabled_control' if matches else 'target_not_found')
            self.token.wait(.05)
            self.backend.guard(window, profile, foreground=False)
            controls = self.backend.controls(window, profile)
        if control['role'] != 'CheckBox' or control['state'] not in (0, 1):
            raise UIAError('unsupported')
        identity = {'window': window, 'runtime_id': control['runtime_id'], 'automation_id': control['automation_id']}
        if expected is not None and identity != expected:
            raise UIAError('stale_target')
        if operation == 'observe':
            return {'identity': identity, 'state': control['state']}
        # Native toggle resolves this exact runtime ID again, reads readiness,
        # rechecks desktop + foreground + process identity, then calls once.
        self.token.raise_if_cancelled()
        self.backend.guard(window, profile, foreground=True)
        changed = control['state'] != int(arguments['checked'])
        if changed:
            self.backend.toggle(window, profile, control, self.token)
        return {'identity': identity, 'before': control['state'], 'dispatched': changed}


class WorkerClient:
    """One owned UIA process per operation; hung COM never keeps a late worker alive."""
    def __init__(self, timeout=6.0):
        self.timeout = timeout

    def request(self, operation, profile, arguments, token, expected=None):
        token.raise_if_cancelled()
        if os.name != 'nt' or getattr(sys, 'frozen', False):
            raise UIAError('unsupported')
        payload = json.dumps({'operation': operation, 'profile': asdict(profile),
                              'arguments': arguments, 'expected': expected})
        process = subprocess.Popen([sys.executable, '-B', '-m', 'asher.tools.uia_worker'],
                                   cwd=Path(__file__).resolve().parents[2], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   text=True, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
        deadline = time.monotonic() + self.timeout
        try:
            first = True
            while True:
                token.raise_if_cancelled()
                if time.monotonic() >= deadline:
                    raise UIAError('timeout_unknown' if operation == 'toggle' else 'timeout')
                try:
                    output, _ = process.communicate(payload if first else None, timeout=.05)
                    break
                except subprocess.TimeoutExpired:
                    first = False
            token.raise_if_cancelled()
            if process.returncode or len(output) > 131072:
                raise UIAError('worker_failed')
            response = json.loads(output)
            if 'error' in response:
                raise UIAError(response['error'])
            return response
        except (ValueError, OSError) as error:
            raise UIAError('worker_failed') from error
        finally:
            if process.poll() is None:
                process.kill()  # Only the owned helper, NEVER the target application.
            process.communicate(timeout=2)


class UIATools:
    POST = 'The same permitted checkbox independently reports the requested checked state.'
    METHOD = 'windows.uia.independent_toggle_state'
    READ_POST = 'Two independent observations agree on the permitted UIA snapshot.'
    READ_METHOD = 'windows.uia.independent_snapshot'

    def __init__(self, profiles=(), client=None, configuration_error=False):
        self.profiles = {p.key: p for p in profiles}
        self.client = client or WorkerClient()
        self.configuration_error = configuration_error

    def definitions(self):
        properties = {'target': {'type': 'string', 'minLength': 1, 'maxLength': 80}}
        def schema(fields, required):
            return {'type': 'object', 'properties': fields, 'required': required, 'additionalProperties': False}
        preview = lambda a: (a['target'], 'Inspect explicitly permitted UIA controls', {'target': a['target']})
        selection = {**properties, 'automation_id': {'type': 'string', 'maxLength': 200},
                     'name': {'type': 'string', 'maxLength': 200}, 'role': {'type': 'string', 'enum': ['CheckBox']},
                     'checked': {'type': 'boolean'}}
        return (
            ToolDefinition('uia.windows', 'Enumerate only an owner-configured exact window/process target.',
                schema(properties, ['target']), ToolPolicy('computer_control', RiskLevel.SENSITIVE), 15,
                lambda a, c: self.run('windows', a, c), preview, idempotent=True,
                verifier=lambda a, c, r: self.verify_snapshot('windows', a, c, r),
                expected_postcondition=self.READ_POST, verification_method=self.READ_METHOD),
            ToolDefinition('uia.inspect', 'Read only allowlisted checkbox metadata; no edit/password values.',
                schema(properties, ['target']), ToolPolicy('computer_control', RiskLevel.SENSITIVE), 15,
                lambda a, c: self.run('inspect', a, c), preview, idempotent=True,
                verifier=lambda a, c, r: self.verify_snapshot('inspect', a, c, r),
                expected_postcondition=self.READ_POST, verification_method=self.READ_METHOD),
            ToolDefinition('uia.set_checked', 'Set one permitted checkbox using UIA Toggle and independent state observation. No fallback.',
                schema(selection, ['target', 'role', 'checked']), ToolPolicy('computer_control', RiskLevel.SENSITIVE), 15,
                lambda a, c: self.run('toggle', a, c),
                lambda a: (a['target'], 'Set the selected checkbox to ' + str(a['checked']), dict(a)),
                verifier=self.verify, expected_postcondition=self.POST, verification_method=self.METHOD),
        )

    def run(self, operation, arguments, context):
        profile = self.profiles.get(arguments['target'])
        if not profile:
            return _failure(context, 'unsupported' if self.configuration_error else 'target_not_permitted',
                            'Configure an explicit local UIA profile before using this target.')
        if operation == 'toggle' and not arguments.get('automation_id') and not arguments.get('name'):
            return _failure(context, 'invalid_selector', 'Supply an automation ID or exact control name.')
        if arguments.get('automation_id') and arguments['automation_id'] not in profile.automation_ids:
            return _failure(context, 'target_not_permitted', 'The control is outside this profile.')
        if context.dry_run:
            return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                'Dry run: profile and selector checked; no UIA worker or input started.',
                (Evidence('dry_run', 'No UI interaction'),), dry_run=True)
        try:
            receipt = self.client.request(operation, profile, arguments, context.cancellation)
        except UIAError as error:
            if operation == 'toggle' and error.code in {'timeout_unknown', 'action_unknown', 'worker_failed'}:
                return replace(_failure(context, error.code,
                    'UIA completion is unknown; reconcile before retrying.'), status='paused')
            return _failure(context, error.code, 'UIA stopped safely: ' + error.code)
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
            'UIA snapshot observed.' if operation != 'toggle' else 'UIA request returned; independent evidence determines the outcome.',
            (Evidence('uia_receipt', 'Permitted UIA observation', receipt, source='windows.uia'),),
            status='dispatched_unverified')

    def verify_snapshot(self, operation, arguments, context, result):
        try:
            observed = self.client.request(operation, self.profiles[arguments['target']], arguments, context.cancellation)
        except UIAError as error:
            return VerificationResult(EvidenceGrade.INACCESSIBLE, self.READ_POST, self.READ_METHOD,
                                      summary='Snapshot observation unavailable: ' + error.code)
        matches = observed == result.evidence[0].data
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.PARTIAL,
            self.READ_POST, self.READ_METHOD,
            (Evidence('observed_snapshot', 'Independent permitted UIA snapshot', observed, source=self.READ_METHOD),),
            'Snapshot stable.' if matches else 'Snapshot changed between observations.')

    def verify(self, arguments, context, result):
        receipt = next((e.data for e in result.evidence if e.kind == 'uia_receipt'), None)
        if not receipt:
            return VerificationResult(EvidenceGrade.INACCESSIBLE, self.POST, self.METHOD)
        try:
            observed = self.client.request('observe', self.profiles[arguments['target']], arguments,
                                           context.cancellation, receipt['identity'])
        except UIAError as error:
            return VerificationResult(EvidenceGrade.INACCESSIBLE, self.POST, self.METHOD,
                                      summary='Postcondition unavailable: ' + error.code)
        matched = (observed['identity'] == receipt['identity'] and observed['state'] == int(arguments['checked']))
        evidence = Evidence('observed_change' if receipt['dispatched'] and matched else 'observed_state',
                            'Independent UIA checkbox state observation', observed, source=self.METHOD)
        return VerificationResult(EvidenceGrade.CONFIRMED if matched else EvidenceGrade.PARTIAL,
                                  self.POST, self.METHOD, (evidence,),
                                  'Requested state observed.' if matched else 'Requested state not observed; do not replay automatically.')
