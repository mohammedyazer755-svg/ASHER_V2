"""P03 tool contracts. OS controls are fixtures unless a test explicitly says NTFS."""
from dataclasses import replace
from itertools import count
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.tools.files import FileTools
from asher.tools.registry import ToolContext
from asher.tools.windows import AppCatalog, AppEntry, AppResolution
from asher.types import ActionOutcome, AuthMethod, ToolCall


class VerifiedOperationsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-p03-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.controller = CompanionController(replace(AsherConfig.load(self.root), dry_run=False))
        self.registry = self.controller.registry
        self.session = self.controller.create_owner_session()
        self.tools = FileTools([self.root], protected_paths=[self.controller.config.runtime.database])

    def execute(self, name, arguments, *, dry_run=False, approve=True, method=AuthMethod.DEVICE_CREDENTIAL):
        call = ToolCall(name, arguments)
        context = ToolContext(self.session, CancellationToken(), dry_run)
        result = self.registry.execute(call, context)
        if approve and result.outcome is ActionOutcome.WAITING_OWNER:
            identity = result.evidence[0].data['confirmation_id']
            # Test fixture only; no claim of Windows Hello authentication.
            confirmation = self.registry.confirmations.approve(identity, self.session, method)
            result = self.registry.execute(replace(call, confirmation=confirmation), context)
        return result

    def test_mutations_wait_for_device_auth_and_voice_cannot_approve(self):
        path = self.root / 'new'
        pending = self.execute('files.mkdir', {'path': str(path)}, approve=False)
        self.assertEqual(pending.outcome, ActionOutcome.WAITING_OWNER)
        self.assertFalse(path.exists())
        with self.assertRaises(PermissionError):
            self.registry.confirmations.approve(pending.evidence[0].data['confirmation_id'], self.session, AuthMethod.VOICE)
        self.assertFalse(path.exists())

    def test_text_create_is_exclusive_and_verifies_exact_crlf_bytes(self):
        path = self.root / 'new.txt'
        result = self.execute('files.write_text', {'path': str(path), 'content': 'one\r\ntwo\n'})
        self.assertEqual(result.outcome, ActionOutcome.VERIFIED)
        self.assertEqual(path.read_bytes(), b'one\r\ntwo\n')
        refused = self.execute('files.write_text', {'path': str(path), 'content': 'replace'})
        self.assertEqual(refused.error_code, 'overwrite_refused')
        self.assertEqual(path.read_bytes(), b'one\r\ntwo\n')

    def test_create_does_not_touch_legacy_staging_file(self):
        path = self.root / 'new.txt'
        staging = self.root / 'new.txt.asher-tmp'
        staging.write_text('unrelated fixture')
        self.execute('files.write_text', {'path': str(path), 'content': 'new'})
        self.assertEqual(staging.read_text(), 'unrelated fixture')

    def test_missing_parent_fails_before_any_directory_creation(self):
        path = self.root / 'missing' / 'file.txt'
        result = self.execute('files.write_text', {'path': str(path), 'content': 'new'})
        self.assertEqual(result.error_code, 'parent_missing')
        self.assertFalse(path.parent.exists())

    def test_directory_copy_move_have_independent_postconditions(self):
        directory = self.root / 'folder'
        self.assertEqual(self.execute('files.mkdir', {'path': str(directory)}).outcome, ActionOutcome.VERIFIED)
        source = self.root / 'source.bin'
        source.write_bytes(b'public fixture bytes')
        copy = directory / 'copy.bin'
        self.assertEqual(self.execute('files.copy', {'source': str(source), 'destination': str(copy)}).outcome, ActionOutcome.VERIFIED)
        moved = directory / 'moved.bin'
        self.assertEqual(self.execute('files.move', {'source': str(copy), 'destination': str(moved)}).outcome, ActionOutcome.VERIFIED)
        self.assertFalse(copy.exists())
        self.assertEqual(source.read_bytes(), moved.read_bytes())

    def test_copy_move_never_overwrite_destination(self):
        source, destination = self.root / 'source', self.root / 'destination'
        source.write_text('source')
        destination.write_text('preserve')
        for name in ('files.copy', 'files.move'):
            result = self.execute(name, {'source': str(source), 'destination': str(destination)})
            self.assertFalse(result.success)
            self.assertEqual(destination.read_text(), 'preserve')
            self.assertEqual(source.read_text(), 'source')

    def test_dry_run_does_not_create_copy_move_or_delete(self):
        source = self.root / 'source'
        source.write_text('preserve')
        operations = [('files.mkdir', {'path': str(self.root / 'folder')}),
                      ('files.write_text', {'path': str(self.root / 'new'), 'content': 'no'}),
                      ('files.copy', {'source': str(source), 'destination': str(self.root / 'copy')}),
                      ('files.move', {'source': str(source), 'destination': str(self.root / 'move')}),
                      ('files.delete', {'path': str(source)})]
        before = set(self.root.iterdir())
        for name, arguments in operations:
            self.assertEqual(self.execute(name, arguments, dry_run=True).outcome, ActionOutcome.DRY_RUN)
        self.assertEqual(set(self.root.iterdir()) - {self.controller.config.runtime.audit_log}, before)
        self.assertEqual(source.read_text(), 'preserve')

    def test_outside_roots_denied_for_both_source_and_destination(self):
        source = self.root / 'source'
        source.write_text('preserve')
        outside = self.root.parent / 'outside-p03'
        for arguments in ({'source': str(source), 'destination': str(outside)},
                          {'source': str(outside), 'destination': str(self.root / 'copy')}):
            self.assertFalse(self.execute('files.copy', arguments).success)
        with self.assertRaises(PermissionError): self.tools._resolve(str(self.root / '..' / outside.name))
        self.assertFalse(outside.exists())

    def test_runtime_database_is_protected(self):
        database = self.controller.config.runtime.database
        result = self.execute('files.move', {'source': str(database), 'destination': str(self.root / 'db-copy')})
        self.assertFalse(result.success)
        self.assertTrue(database.exists())

    def test_hard_link_alias_is_denied(self):
        source, link = self.root / 'source', self.root / 'hardlink'
        source.write_text('fixture')
        os.link(source, link)
        with self.assertRaises(PermissionError): self.tools._resolve(str(link))

    @unittest.skipUnless(os.name == 'nt', 'Actual Windows junction test')
    def test_actual_ntfs_junction_outside_root_is_denied_without_touching_target(self):
        with tempfile.TemporaryDirectory(prefix='asher-p03-outside-') as other:
            target = Path(other)
            (target / 'preserve.txt').write_text('preserve')
            link = self.root / 'junction'
            created = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True)
            self.assertEqual(created.returncode, 0, 'NTFS junction could not be created')
            try:
                with self.assertRaises(PermissionError): self.tools._resolve(str(link / 'preserve.txt'))
                result = self.execute('files.write_text', {'path': str(link / 'new.txt'), 'content': 'no'})
                self.assertFalse(result.success)
                self.assertFalse((target / 'new.txt').exists())
                self.assertEqual((target / 'preserve.txt').read_text(), 'preserve')
            finally:
                if link.is_junction(): os.rmdir(link)  # Remove only this newly-created junction, never its target.

    @unittest.skipUnless(os.name == 'nt', 'Windows path grammar')
    def test_alternate_stream_device_and_ambiguous_windows_paths_are_denied(self):
        for value in (str(self.root / 'file.txt:stream'), str(self.root / 'NUL.txt'), str(self.root / 'COM¹.txt'), str(self.root / 'CONOUT$'),
                      str(self.root / 'trailing.'), '\\\\?\\C:\\Windows\\file', '\\\\host\\share\\file'):
            with self.subTest(path=value), self.assertRaises(PermissionError): self.tools._resolve(value)

    def test_reparse_attribute_is_denied_even_if_target_resolves_inside_root(self):
        folder = self.root / 'folder'
        folder.mkdir()
        original = Path.lstat
        def inspect(path, *args, **kwargs):
            value = original(path, *args, **kwargs)
            return SimpleNamespace(st_mode=value.st_mode, st_file_attributes=0x400) if path == folder else value
        with patch.object(Path, 'lstat', inspect), self.assertRaises(PermissionError):
            self.tools._resolve(str(folder / 'new.txt'))

    def test_cancelled_copy_does_not_start_a_destination(self):
        source = self.root / 'source'
        source.write_text('fixture')
        token = CancellationToken()
        token.cancel()
        context = ToolContext(self.session, token, False, {'call_id': 'copy', 'tool_name': 'files.copy'})
        with self.assertRaises(CancelledError):
            self.tools.copy_file({'source': str(source), 'destination': str(self.root / 'new')}, context)
        self.assertFalse((self.root / 'new').exists())

    def test_no_permanent_delete_fallback(self):
        path = self.root / 'preserve'
        path.write_text('fixture')
        with patch.dict('sys.modules', {'send2trash': None}):
            result = self.execute('files.delete', {'path': str(path)})
        self.assertFalse(result.success)
        self.assertTrue(path.exists())

    def window_fixture(self, windows):
        entry = AppEntry('Notepad', 'command', ('notepad.exe',))
        return (patch.object(AppCatalog, 'resolve', return_value=AppResolution(entry)),
                patch('asher.tools.windows.visible_windows', return_value=windows),
                patch('asher.tools.windows.window_process_id', return_value=123),
                patch('asher.tools.windows.process_image', return_value='notepad.exe'))

    def test_focus_reads_back_foreground_and_requires_process_match(self):
        patches = self.window_fixture([(17, 'Fixture - Notepad')])
        with patches[0], patches[1], patches[2], patches[3], \
             patch('asher.tools.windows.focus_window', return_value=True), patch('asher.tools.windows.foreground_window', return_value=17):
            result = self.execute('app.focus', {'app_name': 'Notepad'})
        self.assertEqual(result.outcome, ActionOutcome.VERIFIED)

    def test_wrong_process_and_ambiguous_windows_never_receive_input(self):
        patches = self.window_fixture([(17, 'Fixture - Notepad'), (18, 'Other - Notepad')])
        with patches[0], patches[1], patches[2], patches[3], patch('asher.tools.windows.focus_window') as focus:
            self.assertFalse(self.execute('app.focus', {'app_name': 'Notepad'}).success)
            focus.assert_not_called()
        patches = self.window_fixture([(17, 'Fixture - Notepad')])
        with patches[0], patches[1], patches[2], patch('asher.tools.windows.process_image', return_value='wrong.exe'), \
             patch('asher.tools.windows.request_window_close') as close:
            self.assertFalse(self.execute('app.close', {'app_name': 'Notepad'}).success)
            close.assert_not_called()

    def test_explicit_handle_selects_only_one_matching_window(self):
        patches = self.window_fixture([(17, 'Fixture - Notepad'), (18, 'Other - Notepad')])
        with patches[0], patches[1], patches[2], patches[3], patch('asher.tools.windows.focus_window', return_value=True) as focus, \
             patch('asher.tools.windows.foreground_window', return_value=18):
            self.assertEqual(self.execute('app.focus', {'app_name': 'Notepad', 'window_handle': 18}).outcome, ActionOutcome.VERIFIED)
        focus.assert_called_once_with(18)

    def test_focus_dispatch_without_matching_foreground_is_unverified(self):
        patches = self.window_fixture([(17, 'Fixture - Notepad')])
        with patches[0], patches[1], patches[2], patches[3], patch('asher.tools.windows.focus_window', return_value=True), \
             patch('asher.tools.windows.foreground_window', return_value=99):
            self.assertEqual(self.execute('app.focus', {'app_name': 'Notepad'}).outcome, ActionOutcome.DISPATCHED_UNVERIFIED)

    def test_uwp_frame_requires_the_expected_child_process(self):
        entry = AppEntry('Calculator', 'start_app', ('Microsoft.WindowsCalculator_8wekyb3d8bbwe!App',))
        with patch.object(AppCatalog, 'resolve', return_value=AppResolution(entry)), \
             patch('asher.tools.windows.visible_windows', return_value=[(17, 'Calculator')]), \
             patch('asher.tools.windows.window_process_id', return_value=1), \
             patch('asher.tools.windows.child_process_ids', return_value=(2,)), \
             patch('asher.tools.windows.process_image', side_effect=lambda pid: 'ApplicationFrameHost.exe' if pid == 1 else 'CalculatorApp.exe'), \
             patch('asher.tools.windows.focus_window', return_value=True), patch('asher.tools.windows.foreground_window', return_value=17):
            self.assertEqual(self.execute('app.focus', {'app_name': 'Calculator'}).outcome, ActionOutcome.VERIFIED)

    def test_uwp_frame_without_matching_child_is_not_controlled(self):
        entry = AppEntry('Calculator', 'start_app', ('Microsoft.WindowsCalculator_8wekyb3d8bbwe!App',))
        with patch.object(AppCatalog, 'resolve', return_value=AppResolution(entry)), \
             patch('asher.tools.windows.visible_windows', return_value=[(17, 'Calculator')]), \
             patch('asher.tools.windows.window_process_id', return_value=1), \
             patch('asher.tools.windows.child_process_ids', return_value=()), \
             patch('asher.tools.windows.process_image', return_value='ApplicationFrameHost.exe'), \
             patch('asher.tools.windows.focus_window') as focus:
            self.assertFalse(self.execute('app.focus', {'app_name': 'Calculator'}).success)
        focus.assert_not_called()

    def test_unsaved_window_remains_unverified_and_is_never_force_terminated(self):
        patches = self.window_fixture([(17, 'Fixture - Notepad')])
        with patches[0], patches[1], patches[2], patches[3], patch('asher.tools.windows.request_window_close', return_value=True), \
             patch('asher.tools.windows.time', SimpleNamespace(monotonic=Mock(side_effect=count(0., 10.)), sleep=Mock(), time=lambda: 0.)), \
             patch('asher.tools.windows.subprocess.Popen') as launch:
            result = self.execute('app.close', {'app_name': 'Notepad'})
        self.assertEqual(result.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertIn('owner decision', result.message)
        launch.assert_not_called()

    def test_graceful_close_is_verified_only_after_independent_absence_check(self):
        patches = self.window_fixture([(17, 'Fixture - Notepad')])
        with patches[0], patches[2], patches[3], patch('asher.tools.windows.visible_windows', side_effect=[[(17, 'Fixture - Notepad')], [], []]), \
             patch('asher.tools.windows.request_window_close', return_value=True) as close:
            self.assertEqual(self.execute('app.close', {'app_name': 'Notepad'}).outcome, ActionOutcome.VERIFIED)
        close.assert_called_once_with(17)

    def test_dry_window_actions_do_not_focus_or_post_close(self):
        with patch('asher.tools.windows.focus_window') as focus, patch('asher.tools.windows.request_window_close') as close:
            for name in ('app.focus', 'app.close'):
                self.assertEqual(self.execute(name, {'app_name': 'Notepad'}, dry_run=True).outcome, ActionOutcome.DRY_RUN)
            focus.assert_not_called()
            close.assert_not_called()

    def test_window_enumeration_and_audio_reads_are_independently_verified(self):
        with patch('asher.tools.windows.visible_windows', return_value=[(17, 'Private title not retained')]):
            result = self.execute('app.windows', {})
        self.assertEqual(result.outcome, ActionOutcome.VERIFIED)
        self.assertNotIn('Private title', str(result.to_dict()))
        class Endpoint:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return SimpleNamespace(volume=.35, muted=False)
        with patch('asher.tools.system.WindowsCoreAudioEndpoint', Endpoint):
            result = self.execute('system.audio_state', {})
        self.assertEqual(result.outcome, ActionOutcome.VERIFIED)
        self.assertIn('35%', result.message)

    def test_key_and_click_dispatch_remain_unverified_after_device_approval(self):
        api = SimpleNamespace(press=Mock(), hotkey=Mock(), click=Mock())
        with patch.dict('sys.modules', {'pyautogui': api}):
            for name, arguments in (('computer.keypress', {'keys': 'enter'}), ('computer.click', {'x': 1, 'y': 1})):
                self.assertEqual(self.execute(name, arguments).outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        api.press.assert_called_once_with('enter')
        api.click.assert_called_once_with(1, 1)

    def test_ocr_outside_roots_is_denied_before_image_or_engine_import(self):
        outside = self.root.parent / 'outside-p03-image.png'
        result = self.execute('computer.ocr', {'image_path': str(outside)})
        self.assertEqual(result.error_code, 'path_denied')
        self.assertEqual(result.outcome, ActionOutcome.FAILED)
