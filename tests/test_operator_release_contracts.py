"""Owner configuration and context fixtures; no real agent or authentication."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from asher.agent.controller import CompanionController
from asher.agent.project_profiles import load_project_profiles
from asher.brain.routing import safe_context
from asher.config import AsherConfig
from asher.memory.working import WorkingMemory


class OperatorReleaseContracts(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory(prefix='asher-release-contract-');self.addCleanup(root.cleanup)
        self.root=Path(root.name);self.config=AsherConfig.load(self.root)

    def test_local_brief_retains_older_context_and_clear_and_scope_boundaries(self):
        memory=WorkingMemory(maximum_turns=4)
        memory.append('one','user','Our project is a plant watering app.',project_id='plants')
        for i in range(8):memory.append('one','assistant','Public answer '+str(i),project_id='plants')
        summary=memory.summary('one',project_id='plants')
        self.assertIn('plant watering',summary)
        self.assertFalse(memory.summary('two',project_id='plants'))
        self.assertFalse(memory.summary('one',project_id='another'))
        context={'local_summary':summary,'local_goal':'Inspect the approved plant project.'}
        self.assertIn('local_summary',safe_context(context,local=True))
        self.assertNotIn('local_summary',safe_context(context,local=False))
        memory.clear('one');self.assertFalse(memory.summary('one',project_id='plants'))

    def profile(self):
        repo=self.root/'repo';repo.mkdir(exist_ok=True)
        return {'id':'public_demo','repo':str(repo.resolve()),'branch':'feature/demo',
                'allowed_files':['app.py'],'adapter':'codex','allow_cloud':True}

    def test_trusted_profile_loads_and_requires_native_review_for_explicit_delegation(self):
        path=self.root/'project-profiles.json'
        path.write_text(json.dumps({'version':1,'profiles':[self.profile()]}))
        profiles=load_project_profiles(path)
        adapter=Mock();adapter.probe_capabilities.return_value=__import__('asher.agent.project_contracts',fromlist=['AgentCapabilities']).AgentCapabilities(provider='codex',version='fixture')
        # Explicit fixture adapter prevents contacting a real CLI during setup.
        c=CompanionController(self.config,project_profiles=profiles,coding_adapters={'codex':adapter});self.addCleanup(c.close)
        c.planner.ollama=c.planner.openai=None;s=c.create_owner_session()
        reply=c.handle_text('delegate to profile public_demo: fix the public application file',s)
        self.assertIsNotNone(reply.confirmation_id)
        pending=c.registry.confirmations.get(reply.confirmation_id)
        self.assertEqual(pending.preview['allowed_files'],['app.py'])
        self.assertFalse(pending.preview['push'])
        adapter.submit.assert_not_called()
        self.assertFalse(any(schema['name']=='project.supervise' for schema in c.registry.schemas_for(s)))
        c.planner.openai=c.planner.ollama=None;s=c.create_owner_session()
        pending=c.handle_text('delegate to profile public_demo: improve app.py within its approved scope',s)
        self.assertIsNotNone(pending.confirmation_id)
        self.assertEqual(c.loop.active.plan.steps[0].call.tool_name,'project.supervise')
        adapter.open_session.assert_not_called()
        self.assertNotIn('project.supervise',{r['name'] for r in c.registry.schemas_for(s)})

    def test_invalid_configuration_disables_delegation_without_breaking_text(self):
        path=self.root/'project-profiles.json';profile=self.profile();profile['allowed_files']=['.env']
        path.write_text(json.dumps({'version':1,'profiles':[profile]}))
        with self.assertRaises(ValueError):load_project_profiles(path)
        c=CompanionController(self.config);self.addCleanup(c.close);c.planner.openai=c.planner.ollama=None
        self.assertTrue(c.project_configuration_warning)
        s=c.create_owner_session();reply=c.handle_text('delegate to profile public_demo: do a task',s)
        self.assertIn('not configured',reply.text)
        self.assertIsNone(reply.confirmation_id)


if __name__=='__main__':unittest.main()
