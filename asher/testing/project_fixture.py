"""Explicitly disposable Git/agent/auth fixtures, never a live integration."""
from dataclasses import replace
from pathlib import Path
import subprocess

from asher.agent.controller import CompanionController
from asher.agent.mock_coding import MockCodingAgentAdapter, ReplayTurn
from asher.agent.project_contracts import ProjectProfile, TestCommand, AgentStatus
from asher.config import AsherConfig
from asher.security.strong_auth import StrongAuthResult
from asher.types import ExecutionPlan, PlanStep, ToolCall


GOOD = 'def add(a, b):\n    return a + b\n'
BAD = 'def add(a, b):\n    return 0\n'


def seed_repository(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    (root / 'tests').mkdir()
    (root / 'app.py').write_text('def add(a, b):\n    return a - b\n', encoding='utf-8')
    (root / 'notes.txt').write_text('Preserve this fixture file.\n', encoding='utf-8')
    (root / 'tests' / 'test_app.py').write_text(
        'import unittest\nfrom app import add\nclass AdditionTests(unittest.TestCase):\n'
        '    def test_addition(self):\n        self.assertEqual(add(2, 3), 5)\n', encoding='utf-8')
    for args in [('init', '-b', 'fixture'), ('config', '--local', 'core.autocrlf', 'false'),
                 ('add', '--', 'app.py', 'notes.txt', 'tests/test_app.py'),
                 ('-c', 'user.name=ASHER fixture', '-c', 'user.email=fixture@local.invalid',
                  '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=' + str(root / 'no-hooks'),
                  'commit', '-m', 'Disposable fixture baseline')]:
        subprocess.run(('git', '-C', str(root), *args), check=True, capture_output=True)
    return root


class FixtureAuthenticator:
    """Unit/demo injection only. Does not invoke or impersonate Windows Hello."""
    def verify(self, prompt):
        return StrongAuthResult(True, 'fixture', 'Disposable test approval')


def scenario_turns(scenario):
    return {
        'good': (ReplayTurn((('app.py', GOOD),)),),
        'bad': (ReplayTurn((('app.py', BAD),)),),
        'scope': (ReplayTurn((('notes.txt', 'Out-of-scope fixture change\n'),)),),
        'quota': (ReplayTurn(statuses=(AgentStatus.QUOTA,)),),
        'repair': (ReplayTurn((('app.py', BAD),)), ReplayTurn((('app.py', GOOD),))),
    }[scenario]


def fixture_controller(root, turns, *, retries=0, wall_seconds=20):
    root = Path(root).resolve()
    profile = ProjectProfile('fixture', root / 'repo', 'fixture', root / 'repo',
                             ('app.py',), (TestCommand.unittest(),), max_retries=retries, wall_seconds=wall_seconds)
    adapter = MockCodingAgentAdapter(turns)
    controller = CompanionController(replace(AsherConfig.load(root / 'runtime'), dry_run=False),
        project_profiles=(profile,), coding_adapters={'mock': adapter}, strong_authenticator=FixtureAuthenticator())
    controller.planner.ollama = controller.planner.openai = None
    return controller, adapter, profile


def fixture_plan():
    return ExecutionPlan('Repair disposable addition fixture',
        (PlanStep(ToolCall('project.supervise', {'profile_id': 'fixture', 'goal': 'Make add return the sum; preserve tests.'},
                           call_id='fixture-project-call'), 'Check fixture', step_id='fixture-project-step'),), plan_id='fixture-project-job')


def execute_fixture(controller):
    session = controller.create_owner_session()
    updates = controller.loop.start(fixture_plan(), session, dry_run=False)
    confirmation = updates[-1].confirmation_id
    if not confirmation:
        raise AssertionError('Sensitive fixture bypassed the real policy confirmation path')
    reply = controller.approve(confirmation, session, device_authenticated=True)
    return reply, session
