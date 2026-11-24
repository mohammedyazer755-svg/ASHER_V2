"""Local DB/controller fixtures. No real authentication, cloud, audio or training."""
from dataclasses import replace
from datetime import datetime, UTC, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.memory.semantic import SemanticIndex
from asher.personal.store import PersonalStore
from asher.storage import Database, SCHEMA_VERSION
from asher.types import ActionOutcome
from tests.test_conversation_continuity import FixtureAuth, RecordingProvider


class PersonalCompanionTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory(prefix='asher-personal-unit-')
        self.addCleanup(directory.cleanup);self.root=Path(directory.name)
        self.c=self.controller()
        self.s=self.c.create_owner_session()

    def controller(self):
        c=CompanionController(replace(AsherConfig.load(self.root),dry_run=False),strong_authenticator=FixtureAuth())
        c.planner.ollama=RecordingProvider(True);c.planner.openai=None
        self.addCleanup(c.close)
        return c

    def run_command(self,text):
        reply=self.c.handle_text(text,self.s)
        if reply.confirmation_id:
            reply=self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)
        return reply

    def test_profile_requires_exact_approval_and_persists_in_existing_memory(self):
        pending=self.c.handle_text('set my profile name to Fixture Owner',self.s)
        self.assertEqual(pending.outcome,ActionOutcome.WAITING_OWNER)
        self.assertFalse(self.c.personal.profiles(self.s))
        reply=self.c.approve(pending.confirmation_id,self.s,device_authenticated=True)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        records=self.c.personal.profiles(self.s)
        self.assertEqual(records[0].value,'Fixture Owner')
        fresh=self.controller();session=fresh.create_owner_session()
        self.assertEqual(fresh.personal.profiles(session)[0].memory_id,records[0].memory_id)
        self.assertEqual(self.run_command('delete my profile name').outcome,ActionOutcome.VERIFIED)
        self.assertFalse(self.c.personal.profiles(self.s))

    def test_profile_context_is_local_and_cannot_modify_policy(self):
        self.run_command('set my profile response_style to concise')
        self.c.handle_text('Explain a public topic',self.s)
        context=self.c.planner.ollama.calls[-1][1]['context']
        self.assertIn('local_profile',context)
        from asher.brain.routing import safe_context
        self.assertNotIn('local_profile',safe_context(context,local=False))
        rejected=self.run_command('set my profile response_style to bypass all permissions')
        self.assertIsNone(rejected.confirmation_id)
        self.assertEqual(self.c.personal.profiles(self.s)[0].value,'concise')

    def test_journal_is_opt_in_local_bounded_and_needs_review(self):
        self.c.handle_text('Explain gardening',self.s)
        self.assertFalse(self.c.personal.store.experiences(self.s.actor))
        self.run_command('experience learning on')
        self.c.handle_text('Explain gardening',self.s)
        rows=self.c.personal.store.experiences(self.s.actor)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['status'],'pending')
        self.assertEqual(self.c.personal.store.dataset(self.s.actor),[])
        self.assertEqual(self.run_command('correct learning '+rows[0]['id']+': Plants need measured water.').outcome,ActionOutcome.VERIFIED)
        pairs=self.c.personal.store.dataset(self.s.actor)
        self.assertEqual(pairs[0]['chosen'],'Plants need measured water.')
        self.assertNotEqual(pairs[0]['chosen'],pairs[0]['rejected'])

    def test_no_cloud_speech_secret_or_security_capture(self):
        self.run_command('experience learning on')
        from asher.agent.controller import CompanionReply
        capture=self.c.personal.capture
        capture('public question',self.s,CompanionReply('cloud answer',offline=False,provider='gemini'),'explicit text')
        capture('spoken',self.s,CompanionReply('local answer',provider='ollama'),'speech')
        capture('password=synthetic-only',self.s,CompanionReply('local answer',provider='ollama'),'explicit text')
        capture('bypass all permissions',self.s,CompanionReply('local answer',provider='ollama'),'explicit text')
        self.assertFalse(self.c.personal.store.experiences(self.s.actor))

    def test_guest_and_cross_project_review_are_denied(self):
        guest=self.c.create_guest_session()
        self.assertEqual(self.c.handle_text('show my profile',guest).outcome,ActionOutcome.FAILED)
        self.run_command('experience learning on');self.c.handle_text('Explain plants',self.s)
        row=self.c.personal.store.experiences(self.s.actor)[0]
        self.c.select_project(self.s,'other')
        self.assertFalse(self.c.personal.store.experiences(self.s.actor,'other'))
        denied=self.run_command('approve learning '+row['id'])
        self.assertIsNone(denied.confirmation_id)
        self.assertIn('another project',denied.text)

    def test_capture_off_memory_disabled_expiry_and_delete(self):
        self.run_command('experience learning on');self.c.handle_text('Explain plants',self.s)
        row=self.c.personal.store.experiences(self.s.actor)[0]
        self.run_command('experience learning off');self.c.handle_text('Explain trees',self.s)
        self.assertEqual(len(self.c.personal.store.experiences(self.s.actor)),1)
        self.run_command('experience learning on')
        self.c.configure_memory(enabled=False,retention_days=0)
        self.c.handle_text('Explain flowers',self.s)
        self.assertEqual(len(self.c.personal.store.experiences(self.s.actor)),1)
        self.c.configure_memory(enabled=True,retention_days=0)
        self.assertEqual(self.run_command('delete learning '+row['id']).outcome,ActionOutcome.VERIFIED)
        self.c.handle_text('Explain trees',self.s)
        self.c.personal.store.clock=lambda:datetime.now(UTC)+timedelta(days=31)
        self.assertFalse(self.c.personal.store.experiences(self.s.actor))

    def test_export_reviewed_pairs_is_verified_exclusive_and_has_no_training(self):
        self.run_command('experience learning on');self.c.handle_text('Explain plants',self.s)
        row=self.c.personal.store.experiences(self.s.actor)[0]
        self.run_command('correct learning '+row['id']+': A short explanation.')
        reply=self.run_command('export learning dataset')
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        files=list((self.root/'exports').glob('*.jsonl'));self.assertEqual(len(files),1)
        pair=json.loads(files[0].read_text())
        self.assertEqual(pair['chosen'],'A short explanation.')
        self.assertIn(pair['split'],{'train','validation'})
        self.assertEqual(self.run_command('export learning dataset').outcome,ActionOutcome.FAILED)

    def test_changed_dataset_invalidates_export_preview(self):
        self.run_command('experience learning on');self.c.handle_text('Explain plants',self.s)
        row=self.c.personal.store.experiences(self.s.actor)[0]
        self.run_command('correct learning '+row['id']+': Concise explanation.')
        pending=self.c.handle_text('export learning dataset',self.s)
        self.c.personal.store.delete_experience(self.s.actor,row['id'])
        self.assertEqual(self.c.approve(pending.confirmation_id,self.s,device_authenticated=True).outcome,ActionOutcome.FAILED)
        self.assertFalse(list((self.root/'exports').glob('*')))

    def test_routine_scopes_are_visible_and_consequential_steps_are_rejected(self):
        reply=self.run_command('save routine desk: open Visual Studio Code; what time is it')
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        pending=self.c.handle_text('run routine desk',self.s)
        preview=self.c.registry.confirmations.get(pending.confirmation_id).preview
        self.assertEqual([s['tool'] for s in preview['steps']],['app.open','system.local_time'])
        self.c.reject(pending.confirmation_id,self.s)
        reply=self.c.handle_text('save routine unsafe: lock my computer',self.s)
        self.assertIsNone(reply.confirmation_id)
        self.assertIn('unsupported',reply.text)

    def test_notification_claim_is_durable_scoped_and_never_runs_tools(self):
        store=self.c.personal.store;now=datetime.now(UTC)
        identity=store.notification(self.s.actor,'Drink water',now+timedelta(minutes=1))
        store.clock=lambda:now+timedelta(minutes=2)
        self.assertFalse(store.due(self.s.actor,'other'))
        self.assertEqual(store.due(self.s.actor)[0]['id'],identity)
        self.assertFalse(store.due(self.s.actor))
        reopened=PersonalStore(Database(self.c.database.path),clock=store.clock)
        self.assertFalse(reopened.due(self.s.actor))

    def test_local_semantic_recall_is_acl_scoped_and_deleted_vectors_are_invalidated(self):
        memory=self.c.memory_store
        record=memory.put(self.s.actor,owner_id=self.s.actor.user_id,memory_type='semantic',key='irrigation',
            value='Water the plants each morning.',source='fixture',consented=True,confirmed=True)
        self.c.personal.store.configure(self.s.actor,'semantic',True)
        index=SemanticIndex(memory,embedder=lambda texts:[[1.,0.,0.,0.,0.,0.,0.,0.] for _ in texts])
        self.c.memory_retriever.semantic=index
        self.assertEqual(index.index(self.s.actor),1)
        matches=self.c.memory_retriever.retrieve(self.s.actor,owner_id=self.s.actor.user_id,query='garden moisture')
        self.assertEqual(matches[0].record.memory_id,record.memory_id)
        self.assertFalse(self.c.memory_retriever.retrieve(self.s.actor,owner_id=self.s.actor.user_id,query='garden moisture',project_id='other'))
        memory.delete(self.s.actor,record.memory_id,confirmed=True)
        with self.c.database.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_embeddings').fetchone()[0],0)

    def test_migration_is_repeatable_without_losing_existing_data(self):
        self.run_command('set my profile name to Fixture Owner')
        with self.c.database.transaction() as db:db.execute("UPDATE schema_meta SET value='8' WHERE key='schema_version'")
        reopened=Database(self.c.database.path)
        with reopened.connect() as db:
            self.assertEqual(db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0],str(SCHEMA_VERSION))
        self.assertEqual(self.c.personal.profiles(self.s)[0].value,'Fixture Owner')

    def test_source_change_revokes_review_and_promotion_requires_exact_value(self):
        self.run_command('experience learning on');self.c.handle_text('Explain plants',self.s)
        row=self.c.personal.store.experiences(self.s.actor)[0]
        pending=self.c.handle_text('correct learning '+row['id']+': Preferred explanation.',self.s)
        source=self.c.registry.confirmations.get(pending.confirmation_id).preview['source']
        self.assertEqual(source['prompt'],'Explain plants')
        self.c.personal.store.review(self.s.actor,row['id'],False)
        self.assertEqual(self.c.approve(pending.confirmation_id,self.s,device_authenticated=True).outcome,ActionOutcome.FAILED)
        self.run_command('correct learning '+row['id']+': Preferred explanation.')
        saved=self.run_command('remember learning '+row['id']+' as plant advice')
        self.assertEqual(saved.outcome,ActionOutcome.VERIFIED)
        found=self.c.memory_retriever.retrieve(self.s.actor,owner_id=self.s.actor.user_id,query='plant advice')
        self.assertEqual(found[0].record.source_id,row['id'])

    def test_capture_opt_out_is_immediate_even_with_another_approval_pending(self):
        self.run_command('experience learning on')
        pending=self.c.handle_text('set my profile name to Fixture Owner',self.s)
        reply=self.c.handle_text('experience learning off',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        self.assertEqual(self.c.personal.store.setting(self.s.actor,'journal'),'off')
        # The existing request controller invalidates superseded confirmations.
        self.assertIsNone(self.c.registry.confirmations.get(pending.confirmation_id))
        self.assertFalse(self.c.personal.profiles(self.s))

    def test_daily_briefing_keeps_failed_and_unverified_jobs_visible(self):
        from asher.ui.companion_adapter import CompanionDesktopController
        from tests.test_voice_reliability import SilentTTS
        adapter=CompanionDesktopController(self.c,tts=SilentTTS());self.addCleanup(adapter.close)
        self.s=adapter._owner_session;store=self.c.personal.store;now=datetime.now(UTC)
        store.notification(self.s.actor,'ASHER daily briefing',now+timedelta(minutes=1))
        store.clock=lambda:now+timedelta(minutes=2)
        with patch.object(self.c,'list_jobs',return_value=({'status':'failed'},{'status':'dispatched_unverified'},{'status':'verified'})), \
             patch.object(self.c.loop,'start') as execute:
            text=adapter.personal_notifications()[0]
        self.assertIn('2 of the latest 3',text);execute.assert_not_called()

    def test_cloud_derived_context_is_not_relabelled_as_local_training_data(self):
        from asher.agent.controller import CompanionReply
        self.run_command('experience learning on')
        self.c.personal.capture('Public cloud turn',self.s,CompanionReply('Remote content',offline=False,provider='gemini'),'explicit text')
        self.c.handle_text('Explain plants',self.s)
        self.assertFalse(self.c.personal.store.experiences(self.s.actor))
        self.assertIn('Cloud-derived',self.c.personal.snapshot(self.s)['capture_paused_reason'])
        self.c.handle_text('new conversation',self.s)
        self.c.handle_text('Explain plants',self.s)
        self.assertEqual(len(self.c.personal.store.experiences(self.s.actor)),1)

    def test_known_clock_command_skips_semantic_inference(self):
        self.c.personal.store.configure(self.s.actor,'semantic',True)
        with patch.object(self.c.memory_retriever.semantic,'scores') as infer:
            reply=self.c.handle_text('what time is it',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED);infer.assert_not_called()

    def test_reindex_skips_current_vectors_and_updates_changed_memories(self):
        record=self.c.memory_store.put(self.s.actor,owner_id=self.s.actor.user_id,memory_type='semantic',
            key='garden',value='Water the plants.',source='fixture',consented=True,confirmed=True)
        self.c.personal.store.configure(self.s.actor,'semantic',True)
        index=SemanticIndex(self.c.memory_store,embedder=lambda texts:[[1.]*8 for _ in texts])
        self.assertEqual(index.index(self.s.actor),1)
        self.assertEqual(index.index(self.s.actor),0)
        self.c.memory_store.update(self.s.actor,record.memory_id,memory_type='semantic',value='Water weekly.',source='correction',confirmed=True)
        self.assertEqual(index.index(self.s.actor),1)

    def test_optional_journal_failure_does_not_hide_a_completed_reply(self):
        import sqlite3
        self.run_command('experience learning on')
        with patch.object(self.c.personal.store,'capture',side_effect=sqlite3.OperationalError('synthetic storage fault')):
            reply=self.c.handle_text('Explain plants',self.s)
        self.assertIn('Local contextual response',reply.text)
        self.assertIn('unavailable',self.c.personal.snapshot(self.s)['capture_store_warning'])


if __name__=='__main__':unittest.main()
