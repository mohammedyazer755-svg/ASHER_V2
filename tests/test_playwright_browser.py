"""Comprehensive tests for ASHER P05 Playwright Browser Operator and Owner Handoff."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.security.policy import PolicyEngine, ToolPolicy
from asher.security.sessions import SessionManager
from asher.testing.web_fixture import WebFixtureServer
from asher.tools.playwright_browser import (
    CheckpointResult,
    PLAYWRIGHT_AVAILABLE,
    PlaywrightConfig,
    PlaywrightTools,
    PlaywrightWorker,
    detect_checkpoints,
    is_domain_allowed,
    resolve_safe_path,
    validate_url,
)
from asher.tools.registry import ToolContext, ToolRegistry
from asher.types import (
    ActionOutcome,
    Actor,
    AuthMethod,
    EvidenceGrade,
    ExecutionPlan,
    PlanStep,
    RiskLevel,
    Role,
    SessionContext,
    ToolCall,
)


class PlaywrightSecurityAndValidationTests(unittest.TestCase):
    """Tests for URL validation, domain allowlisting, and filesystem path confinement."""

    def test_domain_allowlist_matching(self) -> None:
        allowed = ("localhost", "127.0.0.1", "example.com")
        self.assertTrue(is_domain_allowed("http://localhost:8080/path", allowed))
        self.assertTrue(is_domain_allowed("http://127.0.0.1:5000", allowed))
        self.assertTrue(is_domain_allowed("https://example.com", allowed))
        self.assertTrue(is_domain_allowed("https://sub.example.com/test", allowed))
        self.assertTrue(is_domain_allowed("https://api.v2.example.com", allowed))

        self.assertFalse(is_domain_allowed("https://evil.com", allowed))
        self.assertFalse(is_domain_allowed("https://notexample.com", allowed))
        self.assertFalse(is_domain_allowed("https://example.com.attacker.com", allowed))

    def test_wildcard_domain_allowlist(self) -> None:
        self.assertTrue(is_domain_allowed("https://anything.org", ("*",)))

    def test_validate_url_rejects_credentials(self) -> None:
        allowed = ("localhost", "127.0.0.1")
        valid, code, msg = validate_url("http://user:password@localhost:8080/dashboard", allowed)
        self.assertFalse(valid)
        self.assertEqual(code, "credentials_in_url")

    def test_validate_url_rejects_invalid_schemes(self) -> None:
        allowed = ("localhost", "127.0.0.1")
        for bad_url in [
            "file:///C:/Windows/win.ini",
            "javascript:alert(1)",
            "data:text/html,<h1>bad</h1>",
            "ftp://localhost/file",
        ]:
            valid, code, msg = validate_url(bad_url, allowed)
            self.assertFalse(valid, f"Expected reject for {bad_url}")
            self.assertEqual(code, "invalid_scheme")

    def test_validate_url_rejects_unallowed_domain(self) -> None:
        allowed = ("localhost", "127.0.0.1")
        valid, code, msg = validate_url("https://malicious-site.com/steal", allowed)
        self.assertFalse(valid)
        self.assertEqual(code, "domain_not_allowed")

    def test_resolve_safe_path_restricts_to_allowed_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            allowed_root = Path(tmp_dir).resolve()
            protected = allowed_root / "database.db"

            # 1. Valid path inside root
            safe_target = allowed_root / "downloads" / "report.txt"
            resolved, code, msg = resolve_safe_path(str(safe_target), (allowed_root,), (protected,))
            self.assertIsNotNone(resolved)
            self.assertEqual(code, "")

            # 2. Path traversal escaping root
            outside_target = allowed_root / ".." / "outside.txt"
            resolved, code, msg = resolve_safe_path(str(outside_target), (allowed_root,), (protected,))
            self.assertIsNone(resolved)
            self.assertEqual(code, "path_traversal")

            # 3. Path colliding with protected runtime database
            resolved, code, msg = resolve_safe_path(str(protected), (allowed_root,), (protected,))
            self.assertIsNone(resolved)
            self.assertEqual(code, "protected_path")


class PlaywrightDryRunTests(unittest.TestCase):
    """Tests that dry-run mode strictly validates arguments without launching browser processes."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name).resolve()
        self.config = PlaywrightConfig(
            allowed_domains=("localhost", "127.0.0.1"),
            allowed_roots=(self.root,),
            protected_paths=(self.root / "protected.db",),
        )
        self.tools = PlaywrightTools(self.config)
        self.owner = Actor("owner-1", "Owner", Role.OWNER)
        now = datetime.now(UTC)
        self.session = SessionContext(
            "session-1",
            self.owner,
            authenticated_at=now,
            expires_at=now + timedelta(hours=1),
            auth_method=AuthMethod.LOCAL_UI,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_dry_run_open_validates_without_launch(self) -> None:
        context = ToolContext(
            session=self.session,
            cancellation=CancellationToken(),
            dry_run=True,
            metadata={"call_id": "call-1", "tool_name": "web.open"},
        )
        result = self.tools.open_url({"url": "http://localhost:8080/test"}, context)
        self.assertTrue(result.success)
        self.assertTrue(result.dry_run)
        self.assertEqual(result.outcome, ActionOutcome.DRY_RUN)
        self.assertFalse(self.tools.worker.is_alive())

    def test_dry_run_open_rejects_unallowed_domain(self) -> None:
        context = ToolContext(
            session=self.session,
            cancellation=CancellationToken(),
            dry_run=True,
            metadata={"call_id": "call-2", "tool_name": "web.open"},
        )
        result = self.tools.open_url({"url": "https://unauthorized.com"}, context)
        self.assertFalse(result.success)
        self.assertEqual(result.error_code, "domain_not_allowed")

    def test_dry_run_download_validates_path(self) -> None:
        context = ToolContext(
            session=self.session,
            cancellation=CancellationToken(),
            dry_run=True,
            metadata={"call_id": "call-3", "tool_name": "web.download"},
        )
        # Inside allowed root
        result = self.tools.download(
            {
                "selector_type": "role",
                "selector_value": "button",
                "target_path": str(self.root / "downloads" / "file.txt"),
            },
            context,
        )
        self.assertTrue(result.success)
        self.assertTrue(result.dry_run)

        # Path traversal rejected even in dry run
        result_traversal = self.tools.download(
            {
                "selector_type": "role",
                "selector_value": "button",
                "target_path": str(self.root / ".." / "outside.txt"),
            },
            context,
        )
        self.assertFalse(result_traversal.success)
        self.assertEqual(result_traversal.error_code, "path_traversal")


@unittest.skipUnless(PLAYWRIGHT_AVAILABLE, "Playwright is required for live integration tests")
class PlaywrightLiveIntegrationTests(unittest.TestCase):
    """Live integration tests running against local WebFixtureServer using Chromium."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = WebFixtureServer()
        cls.base_url = cls.server.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name).resolve()
        self.config = PlaywrightConfig(
            allowed_domains=("localhost", "127.0.0.1"),
            allowed_roots=(self.root,),
            protected_paths=(self.root / "protected.db",),
            headless=True,
            default_timeout_ms=5000,
        )
        self.tools = PlaywrightTools(self.config)
        self.owner = Actor("owner-1", "Owner", Role.OWNER)
        now = datetime.now(UTC)
        self.session = SessionContext(
            "session-1",
            self.owner,
            authenticated_at=now,
            expires_at=now + timedelta(hours=1),
            auth_method=AuthMethod.LOCAL_UI,
        )

    def tearDown(self) -> None:
        self.tools.worker.close()
        self.temp_dir.cleanup()

    def _make_context(self, tool_name: str, cancellation: CancellationToken | None = None) -> ToolContext:
        return ToolContext(
            session=self.session,
            cancellation=cancellation or CancellationToken(),
            dry_run=False,
            metadata={"call_id": f"call-{time.time_ns()}", "tool_name": tool_name},
        )

    def test_open_url_and_independent_verification(self) -> None:
        context = self._make_context("web.open")
        url = f"{self.base_url}/"
        res = self.tools.open_url({"url": url}, context)
        self.assertTrue(res.success)
        self.assertIn(res.status, {"completed", "verified"})

        # Independent verification
        ver = self.tools.verify_open({"url": url}, context, res)
        self.assertEqual(ver.grade, EvidenceGrade.CONFIRMED)
        self.assertTrue(ver.evidence)

    def test_semantic_locators_and_delayed_content(self) -> None:
        # Open delayed content page
        self.tools.open_url({"url": f"{self.base_url}/delayed"}, self._make_context("web.open"))

        # Bounded wait automatically waits for delayed element (rendered after 600ms)
        act_res = self.tools.act(
            {
                "action": "click",
                "selector_type": "role",
                "selector_value": "button",
                "role_name": "Delayed Action Ready",
                "timeout_ms": 4000,
            },
            self._make_context("web.act"),
        )
        self.assertTrue(act_res.success)

        # Inspect revealed content
        inspect_res = self.tools.inspect(
            {"selector_type": "test_id", "selector_value": "delayed-result"},
            self._make_context("web.inspect"),
        )
        self.assertTrue(inspect_res.success)
        self.assertEqual(inspect_res.evidence[0].data.get("element_text"), "Async Content Loaded")

    def test_multi_step_form_and_dom_postcondition_verification(self) -> None:
        # 1. Step 1: Fill name and email
        self.tools.open_url({"url": f"{self.base_url}/form/step1"}, self._make_context("web.open"))
        self.tools.act(
            {"action": "fill", "selector_type": "label", "selector_value": "Full Name", "value": "Jane Doe"},
            self._make_context("web.act"),
        )
        self.tools.act(
            {"action": "fill", "selector_type": "label", "selector_value": "Email Address", "value": "jane@example.com"},
            self._make_context("web.act"),
        )
        self.tools.act(
            {"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Next Step"},
            self._make_context("web.act"),
        )

        # 2. Step 2: Select role and accept terms
        self.tools.act(
            {"action": "select", "selector_type": "label", "selector_value": "Preferred Role", "value": "Manager"},
            self._make_context("web.act"),
        )
        self.tools.act(
            {"action": "check", "selector_type": "label", "selector_value": "Accept Terms and Conditions"},
            self._make_context("web.act"),
        )
        self.tools.act(
            {"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Submit Registration"},
            self._make_context("web.act"),
        )

        # 3. Step 3: Independent postcondition verification on completed page
        verify_ctx = self._make_context("web.verify")
        verify_res = self.tools.verify_page_state(
            {
                "postcondition": "Registration completed for Jane Doe with role Manager",
                "expected_url": "/form/complete",
                "expected_text": "Registration Successful",
                "selector_type": "test_id",
                "selector_value": "record-summary",
                "expected_value": "Record saved for Jane Doe (jane@example.com) with role Manager.",
            },
            verify_ctx,
        )
        self.assertTrue(verify_res.success)
        conf = self.tools.confirm_page_postcondition(
            {"postcondition": "Registration completed for Jane Doe with role Manager"},
            verify_ctx,
            verify_res,
        )
        self.assertEqual(conf.grade, EvidenceGrade.CONFIRMED)

    def test_scoped_file_download_and_disk_verification(self) -> None:
        self.tools.open_url({"url": f"{self.base_url}/download"}, self._make_context("web.open"))
        dl_target = self.root / "downloads" / "sample.txt"

        download_ctx = self._make_context("web.download")
        dl_res = self.tools.download(
            {
                "selector_type": "test_id",
                "selector_value": "download-link",
                "target_path": str(dl_target),
            },
            download_ctx,
        )
        self.assertTrue(dl_res.success)
        self.assertTrue(dl_target.exists())
        self.assertGreater(dl_target.stat().st_size, 0)

        # Verify download
        ver = self.tools.verify_download({"target_path": str(dl_target)}, download_ctx, dl_res)
        self.assertEqual(ver.grade, EvidenceGrade.CONFIRMED)

    def test_checkpoint_captcha_pauses_for_owner_handoff(self) -> None:
        context = self._make_context("web.open")
        res = self.tools.open_url({"url": f"{self.base_url}/checkpoint/captcha"}, context)

        # Checkpoint pauses execution
        self.assertEqual(res.status, "paused")
        self.assertEqual(res.error_code, "checkpoint_detected")
        self.assertEqual(res.outcome, ActionOutcome.PAUSED)
        self.assertIn("owner handoff", res.message.lower())
        self.assertIn("captcha", res.message.lower())
        self.assertEqual(res.evidence[0].kind, "checkpoint_detected")

    def test_checkpoint_login_pauses_for_owner_handoff(self) -> None:
        context = self._make_context("web.open")
        res = self.tools.open_url({"url": f"{self.base_url}/checkpoint/login"}, context)
        self.assertEqual(res.status, "paused")
        self.assertEqual(res.outcome, ActionOutcome.PAUSED)
        self.assertEqual(res.evidence[0].data.get("checkpoint_kind"), "login")

    def test_checkpoint_mfa_pauses_for_owner_handoff(self) -> None:
        context = self._make_context("web.open")
        res = self.tools.open_url({"url": f"{self.base_url}/checkpoint/mfa"}, context)
        self.assertEqual(res.status, "paused")
        self.assertEqual(res.outcome, ActionOutcome.PAUSED)
        self.assertEqual(res.evidence[0].data.get("checkpoint_kind"), "mfa")

    def test_checkpoint_bot_pauses_for_owner_handoff(self) -> None:
        context = self._make_context("web.open")
        res = self.tools.open_url({"url": f"{self.base_url}/checkpoint/bot"}, context)
        self.assertEqual(res.status, "paused")
        self.assertEqual(res.outcome, ActionOutcome.PAUSED)
        self.assertEqual(res.evidence[0].data.get("checkpoint_kind"), "bot_blocked")

    def test_cancellation_during_action(self) -> None:
        token = CancellationToken()
        token.cancel("User aborted browser task")
        context = self._make_context("web.open", cancellation=token)
        with self.assertRaises(CancelledError):
            self.tools.open_url({"url": f"{self.base_url}/"}, context)

    def test_clean_close_terminates_worker(self) -> None:
        self.tools.open_url({"url": f"{self.base_url}/"}, self._make_context("web.open"))
        self.assertTrue(self.tools.worker.is_alive())

        close_res = self.tools.close({}, self._make_context("web.close"))
        self.assertTrue(close_res.success)


@unittest.skipUnless(PLAYWRIGHT_AVAILABLE, "Playwright is required for full controller loop tests")
class PlaywrightControllerLoopTests(unittest.TestCase):
    """End-to-end companion controller and loop execution tests with browser tools."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = WebFixtureServer()
        cls.base_url = cls.server.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name).resolve()
        os.environ["ASHER_BROWSER_ALLOWED_DOMAINS"] = "localhost,127.0.0.1"
        self.controller = CompanionController(AsherConfig.load(self.root))
        self.controller.planner.ollama = self.controller.planner.openai = None
        self.session = self.controller.create_owner_session()

    def tearDown(self) -> None:
        self.controller.loop.cancel()
        # Ensure any opened browser tool is closed
        web_close = self.controller.registry.get("web.close")
        if web_close:
            try:
                ctx = ToolContext(self.session, CancellationToken(), False, {"call_id": "clean", "tool_name": "web.close"})
                web_close.handler({}, ctx)
            except Exception:
                pass
        self.temp_dir.cleanup()

    def test_checkpoint_cannot_resume_by_blindly_replaying_navigation(self) -> None:
        # A plan with two steps:
        # Step 1: Open CAPTCHA checkpoint page (which pauses)
        # Step 2: Verify protected content (after owner solves it)
        plan = ExecutionPlan(
            plan_id="plan-captcha-test",
            goal="Navigate through security checkpoint with owner handoff",
            steps=(
                PlanStep(
                    step_id="step-1",
                    call=ToolCall("web.open", {"url": f"{self.base_url}/checkpoint/captcha"}),
                    description="Open checkpoint page",
                ),
                PlanStep(
                    step_id="step-2",
                    call=ToolCall(
                        "web.verify",
                        {
                            "postcondition": "Protected area reached",
                            "expected_url": "/checkpoint/solved",
                            "expected_text": "Verification Complete",
                        },
                    ),
                    description="Verify solved checkpoint",
                    depends_on=("step-1",),
                ),
            ),
        )

        updates = self.controller.loop.start(plan, self.session, dry_run=False)
        paused_update = next((u for u in updates if u.status == "paused"), None)
        self.assertIsNotNone(paused_update, "Expected plan execution to pause on CAPTCHA checkpoint")
        self.assertTrue(self.controller.loop.active.paused)

        # Simulate owner solving the CAPTCHA in the open browser
        solve_ctx = ToolContext(self.session, CancellationToken(), False, {"call_id": "solve", "tool_name": "web.act"})
        self.controller.registry.get("web.act").handler(
            {"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Simulate Manual Solution"},
            solve_ctx,
        )

        # Owner requests resume
        resume_updates = self.controller.loop.resume_paused(self.session)
        complete_update = next((u for u in resume_updates if u.status == "complete"), None)
        self.assertIsNone(complete_update, "Unreconciled browser steps must not be replayed by generic resume")
        self.assertTrue(self.controller.loop.active.paused)
        self.assertIn('reconciliation', resume_updates[-1].message)


if __name__ == "__main__":
    unittest.main()
