"""Deterministic UIA fixtures. These do not claim real Windows/Hello execution."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from asher.core.cancellation import CancellationToken, CancelledError
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.security.policy import PolicyEngine
from asher.security.sessions import SessionManager
from asher.tools.registry import ToolContext, ToolRegistry
from asher.tools.uia import UIAEngine, UIAError, UIAProfile, UIATools, WorkerClient, load_profiles
from asher.tools.uia_native import NativeUIA
from asher.types import ActionOutcome, Actor, AuthMethod, EvidenceGrade, Role, ToolCall


class FakeUIA:
    def __init__(self):
        self.window = {'handle': 10, 'pid': 20, 'created': 30}
        self.items = [{'automation_id': 'enabled', 'name': 'Enable demonstration', 'role': 'CheckBox',
                       'runtime_id': [42], 'enabled': True, 'visible': True, 'state': 0}]
        self.targets = [self.window]
        self.secure = False
        self.elevated = False
        self.foreground = 10
        self.actions = 0
        self.changes = True
        self.before_action = lambda: None

    def desktop_guard(self):
        if self.secure:
            raise UIAError('secure_desktop')

    def windows(self, profile):
        return deepcopy(self.targets)

    def guard(self, window, profile, foreground=False):
        self.desktop_guard()
        if self.elevated:
            raise UIAError('elevated_target')
        if window not in self.targets:
            raise UIAError('stale_target')
        if foreground and self.foreground != window['handle']:
            raise UIAError('wrong_foreground')

    def controls(self, window, profile):
        return deepcopy([c for c in self.items if c['automation_id'] in profile.automation_ids])

    def toggle(self, window, profile, control, token):
        self.before_action()
        token.raise_if_cancelled()
        self.guard(window, profile, True)
        self.actions += 1
        if self.changes:
            target = next(c for c in self.items if c.get('runtime_id') == control['runtime_id'])
            target['state'] = 1 - target['state']


class FakeClient:
    def __init__(self, backend):
        self.backend = backend
        self.calls = []
        self.observe_hook = lambda: None

    def request(self, operation, profile, arguments, token, expected=None):
        self.calls.append(operation)
        if operation == 'observe':
            self.observe_hook()
        return UIAEngine(self.backend, token, ready_seconds=0).execute(operation, profile, arguments, expected)


class SemanticUIATests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-uia-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.profile = UIAProfile('demo', str((self.root / 'fixture.exe').resolve()), 'Fixture', ('enabled',))
        self.backend = FakeUIA()
        self.client = FakeClient(self.backend)
        self.tools = UIATools((self.profile,), self.client)
        self.registry = ToolRegistry(policy=PolicyEngine(), confirmations=ConfirmationStore(), audit=AuditLog(self.root / 'audit.jsonl'))
        for definition in self.tools.definitions():
            self.registry.register(definition)
        self.session = SessionManager().create(Actor('owner', 'Owner', Role.OWNER), AuthMethod.LOCAL_UI)
        self.context = ToolContext(self.session, CancellationToken(), False, {'step_id': 'step'}, request_id='request')
        self.arguments = {'target': 'demo', 'automation_id': 'enabled', 'role': 'CheckBox', 'checked': True}

    def execute(self, arguments=None, *, approve=True, dry_run=False, name='uia.set_checked'):
        call = ToolCall(name, self.arguments if arguments is None else arguments)
        context = replace(self.context, dry_run=dry_run)
        result = self.registry.execute(call, context)
        if approve and result.outcome is ActionOutcome.WAITING_OWNER:
            # Policy fixture, never used in the live demo or production.
            confirmation = self.registry.confirmations.approve(result.evidence[0].data['confirmation_id'], self.session, AuthMethod.DEVICE_CREDENTIAL)
            result = self.registry.execute(replace(call, confirmation=confirmation), context)
        return result

    def test_independent_observer_confirms_changed_state_with_request_identity(self):
        result = self.execute()
        self.assertEqual(result.outcome, ActionOutcome.VERIFIED)
        self.assertEqual(self.client.calls, ['toggle', 'observe'])
        self.assertEqual(result.verification.request_id, 'request')
        self.assertEqual(result.verification.step_id, 'step')
        self.assertEqual(result.evidence[-1].kind, 'observed_change')
        self.assertEqual(self.backend.actions, 1)

    def test_dispatch_ack_without_state_change_remains_unverified(self):
        self.backend.changes = False
        result = self.execute()
        self.assertEqual(result.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertEqual(result.verification.grade, EvidenceGrade.PARTIAL)
        self.assertFalse(result.retryable)
        self.assertEqual(self.backend.actions, 1)

    def test_already_satisfied_state_does_not_toggle(self):
        self.backend.items[0]['state'] = 1
        self.assertEqual(self.execute().outcome, ActionOutcome.VERIFIED)
        self.assertEqual(self.backend.actions, 0)
        self.assertEqual(self.client.calls, ['toggle', 'observe'])

    def test_changed_name_and_layout_keep_automation_id_identity(self):
        self.backend.items[0]['name'] = 'Renamed after translation'
        self.backend.items.insert(0, {'automation_id': 'unrelated'})
        self.assertEqual(self.execute().outcome, ActionOutcome.VERIFIED)

    def test_exact_name_and_role_can_resolve_allowlisted_control(self):
        args = {k: v for k, v in self.arguments.items() if k != 'automation_id'}
        args['name'] = 'Enable demonstration'
        self.assertEqual(self.execute(args).outcome, ActionOutcome.VERIFIED)

    def test_changed_name_never_falls_back_to_first_control(self):
        self.assertEqual(self.execute({**self.arguments, 'name': 'Old name'}).error_code, 'target_not_found')
        self.assertEqual(self.backend.actions, 0)

    def test_ambiguous_controls_rejected_even_with_same_automation_id(self):
        self.backend.items.append({**self.backend.items[0], 'runtime_id': [43]})
        self.assertEqual(self.execute().error_code, 'ambiguous_target')
        self.assertEqual(self.backend.actions, 0)

    def test_ambiguous_windows_rejected(self):
        self.backend.targets.append({'handle': 11, 'pid': 21, 'created': 31})
        self.assertEqual(self.execute().error_code, 'ambiguous_target')

    def test_missing_window_rejected(self):
        self.backend.targets = []
        self.assertEqual(self.execute().error_code, 'target_not_found')

    def test_disabled_hidden_and_indeterminate_controls_rejected(self):
        for change, code in [({'enabled': False}, 'disabled_control'), ({'visible': False}, 'disabled_control'), ({'state': 2}, 'unsupported')]:
            with self.subTest(change=change):
                self.backend.items[0].update(enabled=True, visible=True, state=0)
                self.backend.items[0].update(change)
                self.assertEqual(self.execute().error_code, code)
        self.assertEqual(self.backend.actions, 0)

    def test_secure_desktop_and_elevation_are_blocked(self):
        for flag, code in [('secure', 'secure_desktop'), ('elevated', 'elevated_target')]:
            setattr(self.backend, flag, True)
            self.assertEqual(self.execute().error_code, code)
            setattr(self.backend, flag, False)
        self.assertEqual(self.backend.actions, 0)

    def test_foreground_change_immediately_before_dispatch_is_blocked(self):
        self.backend.before_action = lambda: setattr(self.backend, 'foreground', 99)
        self.assertEqual(self.execute().error_code, 'wrong_foreground')
        self.assertEqual(self.backend.actions, 0)

    def test_cancellation_before_action_never_sends_input(self):
        self.backend.before_action = lambda: self.context.cancellation.cancel('stop')
        with self.assertRaises(CancelledError):
            self.execute()
        self.assertEqual(self.backend.actions, 0)

    def test_replaced_control_cannot_supply_stale_confirmation_of_effect(self):
        self.client.observe_hook = lambda: self.backend.items[0].update(runtime_id=[77])
        result = self.execute()
        self.assertEqual(result.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertEqual(result.verification.grade, EvidenceGrade.INACCESSIBLE)

    def test_pid_reuse_or_window_replacement_is_unverified(self):
        self.client.observe_hook = lambda: self.backend.window.update(created=999)
        self.assertEqual(self.execute().outcome, ActionOutcome.DISPATCHED_UNVERIFIED)

    def test_timeout_after_possible_dispatch_pauses_without_retry(self):
        self.client.request = Mock(side_effect=UIAError('timeout_unknown'))
        result = self.execute()
        self.assertEqual(result.outcome, ActionOutcome.PAUSED)
        self.assertFalse(result.retryable)
        self.client.request.assert_called_once()

    def test_permission_and_strong_auth_remain_required(self):
        result = self.execute(approve=False)
        self.assertEqual(result.outcome, ActionOutcome.WAITING_OWNER)
        self.assertEqual(self.client.calls, [])
        with self.assertRaises(PermissionError):
            self.registry.confirmations.approve(result.evidence[0].data['confirmation_id'], self.session, AuthMethod.VOICE)
        guest = SessionManager().create(Actor('guest', 'Guest', Role.GUEST), AuthMethod.NONE)
        denied = self.registry.execute(ToolCall('uia.set_checked', self.arguments), replace(self.context, session=guest))
        self.assertEqual(denied.error_code, 'permission_denied')
        self.assertEqual(self.backend.actions, 0)

    def test_modified_confirmation_arguments_are_denied(self):
        pending = self.execute(approve=False)
        approval = self.registry.confirmations.approve(pending.evidence[0].data['confirmation_id'], self.session, AuthMethod.DEVICE_CREDENTIAL)
        result = self.registry.execute(ToolCall('uia.set_checked', {**self.arguments, 'checked': False}, confirmation=approval), self.context)
        self.assertEqual(result.error_code, 'permission_denied')
        self.assertEqual(self.client.calls, [])

    def test_dry_run_starts_no_worker_or_native_read(self):
        self.assertEqual(self.execute(dry_run=True).outcome, ActionOutcome.DRY_RUN)
        self.assertEqual(self.client.calls, [])

    def test_unconfigured_target_and_unpermitted_control_fail_closed(self):
        for change in ({'target': 'other'}, {'automation_id': 'private'}):
            self.assertEqual(self.execute({**self.arguments, **change}).error_code, 'target_not_permitted')
        self.assertEqual(self.client.calls, [])

    def test_no_coordinate_or_keyboard_fallback_schema(self):
        self.assertEqual(self.execute({**self.arguments, 'x': 100}).error_code, 'invalid_arguments')
        self.assertEqual(self.backend.actions, 0)

    def test_inspect_only_returns_permitted_fixture_controls(self):
        self.backend.items.append({'automation_id': 'secret', 'value': 'never emitted'})
        result = self.execute({'target': 'demo'}, name='uia.inspect')
        self.assertNotIn('never emitted', json.dumps(result.to_dict()))
        self.assertEqual(len(result.evidence[0].data['controls']), 1)
        self.assertEqual(result.outcome, ActionOutcome.VERIFIED)
        self.assertEqual(self.client.calls, ['inspect', 'inspect'])

    def test_snapshot_change_is_partial(self):
        original = self.client.request
        def changing(operation, *args):
            result = original(operation, *args)
            self.backend.items[0]['name'] = 'Changed between reads'
            return result
        self.client.request = changing
        result = self.execute({'target': 'demo'}, name='uia.inspect')
        self.assertEqual(result.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)

    def test_ready_wait_reobserves_disabled_control_before_dispatch(self):
        self.backend.items[0]['enabled'] = False
        token = Mock(wraps=CancellationToken())
        token.wait.side_effect = lambda _: self.backend.items[0].update(enabled=True)
        receipt = UIAEngine(self.backend, token, ready_seconds=1).execute('toggle', self.profile, self.arguments)
        self.assertTrue(receipt['dispatched'])
        token.wait.assert_called_once()

    def test_native_tree_prunes_password_subtree_before_reading_name(self):
        native = object.__new__(NativeUIA)
        native.guard = Mock()
        root = Mock()
        root.element_info._element.CurrentIsPassword = True
        root.children.side_effect = AssertionError('Password descendants must not be read')
        module = Mock()
        module.Desktop.return_value.window.return_value.wrapper_object.return_value = root
        with patch.dict('sys.modules', {'pywinauto': module}):
            self.assertEqual(native.controls(self.backend.window, self.profile), [])
        root.children.assert_not_called()

    def test_native_toggle_rechecks_foreground_after_pattern_resolution(self):
        native = object.__new__(NativeUIA)
        control = self.backend.items[0]
        wrapper = Mock()
        native._controls = {tuple(control['runtime_id']): wrapper}
        native.controls = Mock(return_value=[control])
        native.guard = Mock(side_effect=UIAError('wrong_foreground'))
        with self.assertRaisesRegex(UIAError, 'wrong_foreground'):
            native.toggle(self.backend.window, self.profile, control, CancellationToken())
        wrapper.iface_toggle.Toggle.assert_not_called()

    def test_native_guard_rejects_new_ambiguity_after_resolution(self):
        native = object.__new__(NativeUIA)
        native.desktop_guard = Mock()
        native.windows = Mock(return_value=[self.backend.window, {**self.backend.window, 'handle': 22}])
        with self.assertRaisesRegex(UIAError, 'ambiguous_target'):
            native.guard(self.backend.window, self.profile, foreground=True)

    def test_registered_profile_configuration_is_protected_from_file_tools(self):
        from asher.config import AsherConfig
        from asher.tools.catalog import build_registry
        path = self.root / 'profiles.json'
        path.write_text('[]')
        with patch.dict('os.environ', {'ASHER_UIA_PROFILES': str(path)}):
            registry = build_registry(AsherConfig.load(self.root))
        files = registry.get('files.delete').handler.__self__
        self.assertTrue(files._is_protected(path.resolve()))

    def test_worker_cancellation_kills_helper_and_discards_late_response(self):
        process = Mock()
        process.poll.return_value = None
        token = CancellationToken()
        def reply(*args, **kwargs):
            token.cancel('stop')
            return ('{}', '')
        process.communicate.side_effect = reply
        with patch('asher.tools.uia.os.name', 'nt'), patch('asher.tools.uia.subprocess.Popen', return_value=process), patch('asher.tools.uia.subprocess.CREATE_NO_WINDOW', 0, create=True):
            with self.assertRaises(CancelledError):
                WorkerClient().request('toggle', self.profile, self.arguments, token)
        process.kill.assert_called_once()

    def test_profile_configuration_is_strict_and_bounded(self):
        path = self.root / 'profiles.json'
        path.write_text(json.dumps([{'key': 'demo', 'executable': self.profile.executable,
                                   'title': 'Fixture', 'automation_ids': ['enabled']}]))
        self.assertEqual(load_profiles(path), (self.profile,))
        path.write_text('x' * 32769)
        with self.assertRaises(ValueError):
            load_profiles(path)
        self.assertEqual(load_profiles(None), ())

    def test_worker_timeout_kills_only_owned_helper(self):
        process = Mock()
        process.poll.return_value = None
        process.communicate.return_value = ('', '')
        with patch('asher.tools.uia.os.name', 'nt'), patch('asher.tools.uia.subprocess.Popen', return_value=process), patch('asher.tools.uia.subprocess.CREATE_NO_WINDOW', 0, create=True), patch('asher.tools.uia.Path', wraps=Path):
            with self.assertRaisesRegex(UIAError, 'timeout_unknown'):
                WorkerClient(timeout=-1).request('toggle', self.profile, self.arguments, CancellationToken())
        process.kill.assert_called_once()


if __name__ == '__main__':
    unittest.main()
