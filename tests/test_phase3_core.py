from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.security.strong_auth import StrongAuthResult
from asher.ui.recovery import recovery_actions
from asher.ui.conversation_home import format_turn_extras_html
from asher.ui.controller import ConversationTurn
from asher.types import AuthMethod


class _VerifiedDevice:
    def verify(self, _prompt):
        return StrongAuthResult(True, "fixture", "verified")


class Phase3CoreTests(unittest.TestCase):
    def test_recovery_mapping_has_actionable_labels(self):
        cases = {
            "ollama_unavailable": "Start Ollama Service",
            "mic_disconnected": "Select Audio Input",
            "not_found": "Browse App Path",
            "misunderstood_speech": "Edit Spoken Text",
        }
        for code, label in cases.items():
            with self.subTest(code=code):
                self.assertEqual(recovery_actions(code)[0].label, label)

    def test_memory_reference_renders_edit_and_delete_actions(self):
        turn = ConversationTurn("Asher", "You use VS Code", memory_refs=(
            {"memory_id": "mem-123", "key": "editor", "source": "explicit text",
             "confidence": 1.0, "timestamp": "2026-09-27T00:00:00+00:00"},
        ))
        rendered = format_turn_extras_html(turn)
        self.assertIn("Correct this memory", rendered)
        self.assertIn("asher-memory://edit/mem-123", rendered)
        self.assertIn("asher-memory://delete/mem-123", rendered)

    def test_coding_routine_is_previewed_and_stops_at_owner_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            config = replace(AsherConfig.load(directory), dry_run=False)
            companion = CompanionController(config, strong_authenticator=_VerifiedDevice())
            companion.planner.openai = None
            companion.planner.ollama = None
            session = companion.create_owner_session(AuthMethod.LOCAL_UI)
            reply = companion.handle_text("Start my coding session", session)
            self.assertEqual(reply.provider, "local-routine")
            self.assertIsNotNone(reply.confirmation_id)
            pending = companion.loop.active
            self.assertEqual(pending.plan.steps[0].call.tool_name, "routine.approve")
            self.assertEqual(
                [step.call.tool_name for step in pending.plan.steps[1:]],
                ["app.open", "browser.navigate", "system.set_volume", "memory.search"],
            )
            outcomes = [item.result for item in reply.updates if item.result]
            self.assertEqual(len(outcomes), 2)  # preview event and pending checkpoint
            self.assertTrue(all(item.tool_name == "routine.approve" for item in outcomes))
            self.assertEqual(pending.next_index, 0)
            preview = companion.registry.confirmations.get(reply.confirmation_id)
            self.assertIsNotNone(preview)
            self.assertIn("local development dashboard", preview.preview["steps"])
            companion.loop.reject(reply.confirmation_id, session)


if __name__ == "__main__":
    unittest.main()
