"""Synthetic Chrome profile metadata and fake native windows; never owner data."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken
from asher.tools.chrome import ChromeProfiles,ChromeProfileError,ChromeTools
from asher.tools.registry import ToolContext
from asher.types import ActionOutcome,ToolCall


class ChromeProfileTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='asher-profile-test-');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.userdata=self.root/'User Data';self.userdata.mkdir()
        self.info={'Default':{'name':'Personal','user_name':'public@example.invalid'},
                   'Profile 1':{'name':'Work','user_name':'work@example.invalid'}}
        self.write()
        self.profiles=ChromeProfiles(self.userdata)
        self.c=CompanionController(replace(AsherConfig.load(self.root/'runtime'),dry_run=False));self.addCleanup(self.c.close)
        self.c.planner.openai=self.c.planner.ollama=None;self.s=self.c.create_owner_session()
        self.launch=Mock();self.windows=Mock(side_effect=[[],[(17,'Public Chrome')],[(17,'Public Chrome')]])
        self.avatar=Mock(return_value=True)
        self.tools=ChromeTools(self.profiles,executable=lambda:Path('C:/Public/chrome.exe'),launcher=self.launch,
                               windows=self.windows,avatar_observer=self.avatar)
        for definition in self.tools.definitions():self.c.registry._tools[definition.name]=definition

    def write(self):
        for folder in self.info:(self.userdata/folder).mkdir(exist_ok=True)
        (self.userdata/'Local State').write_text(json.dumps({'profile':{'info_cache':self.info},
            'os_crypt':{'encrypted_key':'synthetic-not-a-real-key'}}),encoding='utf-8')

    def execute(self,profile,**extra):
        with patch('asher.tools.chrome.window_process_id',return_value=25),patch('asher.tools.chrome.process_image',return_value='C:/Public/chrome.exe'):
            return self.c.registry.execute(ToolCall('app.open_chrome_profile',{'profile':profile,**extra}),
                ToolContext(self.s,CancellationToken(),False))

    def test_list_then_second_choice_preserves_original_selection_without_models(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('Profiles stay local')):
            listed=self.c.handle_text('open chrome and let me choose an account',self.s)
            self.assertEqual(listed.outcome,ActionOutcome.VERIFIED)
            self.assertIn('Personal',listed.text);self.assertIn('Work',listed.text)
            self.assertNotIn('work@example.invalid',listed.text)
            self.assertIn('waiting_owner',self.c.handle_text('what is my current task',self.s).text)
            with patch('asher.tools.chrome.window_process_id',return_value=25),patch('asher.tools.chrome.process_image',return_value='C:/Public/chrome.exe'):
                selected=self.c.handle_text('the second one',self.s)
        self.assertEqual(selected.outcome,ActionOutcome.VERIFIED)
        self.assertIn('--profile-directory=Profile 1',self.launch.call_args.args[0])
        self.assertEqual(self.launch.call_args.args[0][-1],'about:blank')
        self.assertFalse(self.launch.call_args.kwargs['shell'])

    def test_direct_name_and_email_resolve_locally_without_account_data_in_output(self):
        self.assertEqual(self.profiles.resolve('Work').directory,'Profile 1')
        self.assertEqual(self.profiles.resolve('WORK@EXAMPLE.INVALID').directory,'Profile 1')
        result=self.execute('work@example.invalid')
        self.assertEqual(result.outcome,ActionOutcome.VERIFIED)
        self.assertNotIn('work@example.invalid',str(result.evidence))

    def test_missing_or_ambiguous_profile_never_falls_back_to_default(self):
        with self.assertRaises(ChromeProfileError):self.profiles.resolve('Missing')
        self.info['Default']['name']='Work';self.write()
        with self.assertRaises(ChromeProfileError):self.profiles.resolve('Work')
        result=self.execute('Work')
        self.assertFalse(result.success);self.assertEqual(result.error_code,'ambiguous_target');self.launch.assert_not_called()

    def test_stale_profile_choice_is_refused_before_dispatch(self):
        fingerprint=self.tools._identity(self.profiles.resolve('Work'))
        self.info['Profile 1']['user_name']='different@example.invalid';self.write()
        result=self.execute('Profile 1',expected_identity=fingerprint)
        self.assertFalse(result.success);self.assertEqual(result.error_code,'stale_profile');self.launch.assert_not_called()

    def test_window_presence_or_dispatch_alone_is_never_profile_verification(self):
        self.avatar.return_value=False
        result=self.execute('Work')
        self.assertEqual(result.outcome,ActionOutcome.DISPATCHED_UNVERIFIED)

    def test_wrong_process_cannot_supply_profile_avatar_evidence(self):
        with patch('asher.tools.chrome.window_process_id',return_value=25),patch('asher.tools.chrome.process_image',side_effect=['C:/Public/chrome.exe','C:/Public/other.exe']):
            result=self.c.registry.execute(ToolCall('app.open_chrome_profile',{'profile':'Work'}),
                ToolContext(self.s,CancellationToken(),False))
        self.assertEqual(result.outcome,ActionOutcome.DISPATCHED_UNVERIFIED);self.avatar.assert_not_called()

    def test_guest_and_shared_voice_cannot_read_private_profile_labels(self):
        for shared in (False,True):
            with patch.dict('os.environ',{'ASHER_SHARED_VOICE':'1'}):
                session=self.c.create_shared_voice_session() if shared else self.c.create_guest_session()
                reply=self.c.handle_text('show chrome profiles',session)
                self.assertEqual(reply.outcome,ActionOutcome.FAILED)
                self.assertNotIn('Personal',reply.text);self.assertNotIn('Work',reply.text)

    def test_dry_run_reads_no_profile_metadata_and_launches_nothing(self):
        with patch.object(self.profiles,'list',side_effect=AssertionError('Dry run must not enumerate profiles')):
            result=self.c.registry.execute(ToolCall('app.open_chrome_profile',{'profile':'Work'}),
                ToolContext(self.s,CancellationToken(),True))
        self.assertEqual(result.outcome,ActionOutcome.DRY_RUN);self.launch.assert_not_called()

    def test_linked_metadata_and_traversal_are_refused(self):
        with self.assertRaises(ChromeProfileError):self.profiles.resolve('../Default')
        with patch.object(Path,'is_symlink',return_value=True):
            with self.assertRaises(ChromeProfileError):self.profiles.list()

    def test_profile_label_cannot_inject_chrome_command_line_flags(self):
        self.info['Profile 1']['name']='--remote-debugging-port=9222';self.write()
        self.execute('--remote-debugging-port=9222')
        self.assertEqual(self.launch.call_args.args[0],[str(Path('C:/Public/chrome.exe')),
            '--profile-directory=Profile 1','--ignore-profile-directory-if-not-exists','--new-window','about:blank'])

    def test_new_session_scope_and_cancel_do_not_reuse_old_profile_choices(self):
        self.c.handle_text('show chrome profiles',self.s)
        other=self.c.create_owner_session()
        with patch.object(self.c.planner,'plan',return_value=__import__('asher.brain.plans',fromlist=['ProposedPlan']).ProposedPlan('Public reply',response='No private choices')):
            self.assertFalse(self.c.handle_text('second',other).updates)
        self.c.handle_text('cancel',self.s)
        self.assertFalse(self.c.goal_dialogue._context(self.s.session_id,'').awaiting_chrome)
        self.launch.assert_not_called()

    def test_profile_tools_are_not_exposed_to_cloud_model_schemas(self):
        names={s['name'] for s in self.c.registry.schemas_for(self.s)}
        self.assertNotIn('app.chrome_profiles',names);self.assertNotIn('app.open_chrome_profile',names)

    def test_plain_google_chrome_keeps_the_existing_simple_app_path(self):
        with patch('asher.tools.windows.AppCatalog.resolve',return_value=__import__('asher.tools.windows',fromlist=['AppResolution','AppEntry']).AppResolution(
            __import__('asher.tools.windows',fromlist=['AppEntry']).AppEntry('Google Chrome','command',('chrome.exe',)))):
            self.c.config=replace(self.c.config,dry_run=True)
            reply=self.c.handle_text('open google chrome',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.DRY_RUN);self.launch.assert_not_called()

    def test_named_account_command_does_not_require_an_llm_or_default_profile(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('Profile choice must not reach a model')), \
            patch('asher.tools.chrome.window_process_id',return_value=25),patch('asher.tools.chrome.process_image',return_value='C:/Public/chrome.exe'):
            result=self.c.handle_text('open Chrome in my Work account',self.s)
        self.assertEqual(result.outcome,ActionOutcome.VERIFIED)
        self.assertIn('--profile-directory=Profile 1',self.launch.call_args.args[0])

    def test_duplicate_avatar_labels_cannot_verify_a_specific_profile_directory(self):
        self.info['Default']['name']='Work';self.write()
        result=self.execute('Profile 1')
        self.assertEqual(result.outcome,ActionOutcome.DISPATCHED_UNVERIFIED)
        self.avatar.assert_not_called()

    def test_missing_profile_returns_a_clear_local_error_and_never_creates_a_directory(self):
        result=self.execute('Missing')
        self.assertEqual(result.error_code,'target_not_found')
        self.assertIn('not found',result.message)
        self.assertFalse((self.userdata/'Missing').exists());self.launch.assert_not_called()

    def test_native_observer_worker_has_timeout_and_no_cloud_credentials(self):
        from asher.tools.chrome import observe_profile_avatar
        process=Mock();process.communicate.return_value=(b'{"observed":false}',None);process.returncode=0;process.poll.return_value=0
        with patch.dict('os.environ',{'GEMINI_API_KEY':'synthetic-only','GROQ_API_KEY':'synthetic-only'}), \
            patch('asher.tools.chrome.subprocess.Popen',return_value=process) as spawn:
            self.assertFalse(observe_profile_avatar(17,'Public',CancellationToken(),'C:/Public/chrome.exe'))
        environment=spawn.call_args.kwargs['env']
        self.assertNotIn('GEMINI_API_KEY',environment);self.assertNotIn('GROQ_API_KEY',environment)
        self.assertEqual(spawn.call_args.args[0][-2:],['-m','asher.tools.chrome_profile_worker'])

    def test_page_toolbar_cannot_spoof_the_native_profile_avatar(self):
        from asher.tools.chrome import _native_avatar_matches
        root=SimpleNamespace(element_info=SimpleNamespace(control_type='Window'),handle=17)
        document=SimpleNamespace(element_info=SimpleNamespace(control_type='Document'),handle=0)
        toolbar=Mock();toolbar.element_info=SimpleNamespace(class_name='ToolbarView',control_type='ToolBar')
        toolbar.parent.return_value=document
        button=Mock();button.element_info=SimpleNamespace(class_name='AvatarToolbarButton');button.window_text.return_value='Work'
        toolbar.children.return_value=[button]
        window=Mock();window.descendants.return_value=[toolbar]
        module=SimpleNamespace(Desktop=Mock(return_value=SimpleNamespace(window=lambda **kwargs:window)))
        with patch.dict('sys.modules',{'pywinauto':module}), \
            patch('asher.tools.chrome.window_process_id',return_value=25),patch('asher.tools.chrome.process_image',return_value='C:/Public/chrome.exe'):
            self.assertFalse(_native_avatar_matches(17,'Work','C:/Public/chrome.exe'))
            toolbar.parent.return_value=root
            self.assertTrue(_native_avatar_matches(17,'Work','C:/Public/chrome.exe'))

    def test_natural_profile_chooser_phrases_do_not_open_default_chrome(self):
        for command in ('open Chrome and ask me which account to use','open Chrome and select an account',
                'open Chrome using a different profile'):
            with self.subTest(command=command):
                result=self.c.handle_text(command,self.s)
                self.assertEqual(result.outcome,ActionOutcome.VERIFIED)
                self.assertIn('Choose an existing Chrome profile',result.text)
        self.launch.assert_not_called()

    def test_use_named_choice_remains_bound_to_the_listed_identity(self):
        self.c.handle_text('show chrome profiles',self.s)
        self.info['Profile 1']['user_name']='different@example.invalid';self.write()
        result=self.c.handle_text('use Work account',self.s)
        self.assertEqual(result.outcome,ActionOutcome.FAILED)
        self.assertTrue(any(u.result and u.result.error_code=='stale_profile' for u in result.updates))
        self.launch.assert_not_called()


if __name__=='__main__':unittest.main()
