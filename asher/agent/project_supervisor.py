"""Scoped project supervision, executed exclusively as a registered typed tool."""
from __future__ import annotations

import json
import math
import re
import time
from dataclasses import asdict

from asher.agent.project_contracts import AgentStatus
from asher.agent.project_git import GitInspector, ScopeViolation
from asher.agent.project_store import ProjectStore, profile_hash, fingerprint
from asher.core.cancellation import CancelledError
from asher.core.redaction import contains_prohibited_secret, redact_text
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolDefinition, successful_result
from asher.types import Evidence, EvidenceGrade, RiskLevel, ToolResult, VerificationResult


POSTCONDITION = 'Approved repository paths changed and the immutable approved tests passed.'
METHOD = 'project.git_and_tests'


def scoped_prompt(profile, goal, baseline):
    if contains_prohibited_secret(goal):
        raise ValueError('Remove secrets from the coding goal before delegation')
    return json.dumps({'goal': goal, 'baseline': baseline, 'branch': profile.branch,
        'allowed_files': profile.allowed_files, 'protected_paths': profile.protected_paths,
        'test_commands': [c.argv for c in profile.test_commands],
        'rules': ['Edit only allowed files.', 'Do not commit, push, alter tests or access credentials.',
                  'Agent claims are untrusted; ASHER independently checks Git and tests.'],
        'retry_limit': profile.max_retries}, sort_keys=True)


class ProjectSupervisor:
    def __init__(self, database, profiles, adapters):
        self.store = ProjectStore(database)
        self.profiles = {p.profile_id: p for p in profiles}
        if len(self.profiles) != len(profiles):
            raise ValueError('Duplicate project profile')
        self.adapters = dict(adapters)
        self.fault = lambda *args: None  # deterministic checkpoint injection only
        # Configured providers only; default startup performs no provider probe.
        self.startup_capabilities = self.capabilities()

    def capabilities(self):
        return {name: asdict(adapter.probe_capabilities()) for name, adapter in self.adapters.items()}

    def manual_handoff(self, profile_id, goal):
        """Generate text for owner review; never send it or operate an IDE textbox."""
        from asher.core.cancellation import CancellationToken
        profile = self.profiles[profile_id]
        baseline = GitInspector(profile, CancellationToken(), time.monotonic() + 10).preflight()
        return {'requires_owner_review': True, 'provider': profile.adapter,
                'prompt': scoped_prompt(profile, goal, baseline),
                'next_action': 'Review this scope, then paste into the provider yourself. Completion still requires independent diff/tests.'}

    def reconcile_session(self, run_id, actor):
        row = self.store.get(run_id, actor)
        if not row:
            raise PermissionError('Project task unavailable')
        profile = self.profiles.get(row['profile_id'])
        if not profile or row['profile_hash'] != profile_hash(profile):
            raise ValueError('Saved project scope no longer matches')
        adapter = self.adapters.get(profile.adapter)
        method = getattr(adapter, 'reconcile', None)
        event = method(row['session_id']) if method else None
        evidence = {'provider': profile.adapter, 'observed_status': event.status.value if event else 'unknown',
                    'retry_after_seconds': event.retry_after if event else None,
                    'resubmitted': False, 'next_action': 'Review saved scope and provider session; automatic replay is unsupported.'}
        self.store.observation(run_id, evidence)
        return evidence

    def reconcile_sessions(self):
        # P06 owns the recovery decision. This read-only adapter observation cannot
        # claim/replay a job, grant approval or promote an outcome to verified.
        with self.store.database.connect() as c:
            rows = c.execute("SELECT run_id,actor_id FROM project_runs WHERE status IN ('unknown_reconcile','paused')").fetchall()
        for row in rows:
            try:
                self.reconcile_session(row['run_id'], row['actor_id'])
            except (ValueError, PermissionError):
                pass

    def definitions(self):
        if not self.profiles:
            return ()
        return (ToolDefinition('project.supervise', 'Supervise an explicitly configured coding project.',
            {'type': 'object', 'properties': {
                'profile_id': {'type': 'string', 'enum': sorted(self.profiles)},
                'goal': {'type': 'string', 'minLength': 1, 'maxLength': 2000}},
             'required': ['profile_id', 'goal'], 'additionalProperties': False},
            ToolPolicy('project_supervision', RiskLevel.SENSITIVE), 130, self.run, self.preview,
            verifier=self.verify, idempotent=False, model_visible=False,
            expected_postcondition=POSTCONDITION, verification_method=METHOD),)

    def preview(self, args):
        profile = self.profiles[args['profile_id']]
        return (profile.profile_id, 'Modify the scoped project and execute its approved tests.',
            {'profile_hash': profile_hash(profile), 'goal': redact_text(args['goal']),
             'branch': profile.branch, 'allowed_files': list(profile.allowed_files),
             'commands': [list(c.argv) for c in profile.test_commands],
             'max_retries': profile.max_retries, 'seconds': profile.wall_seconds,
             'provider': profile.adapter, 'cloud': profile.allow_cloud,
             'context': 'Only approved file contents and scoped prompt sent to the live provider.',
             'commit': False, 'push': False})

    def _result(self, context, status, message, report=None):
        return ToolResult(context.metadata['call_id'], 'project.supervise',
            status in {'verified', 'partial'}, 'ok' if status in {'verified', 'partial'} else status, message,
            evidence=(Evidence('project_report', 'Independent local supervisor report', report or {}, source=METHOD),))

    def run(self, args, context):
        profile = self.profiles[args['profile_id']]
        adapter = self.adapters.get(profile.adapter)
        deadline = time.monotonic() + profile.wall_seconds
        run_id = context.metadata['call_id']
        actor = context.session.actor.user_id
        if self.store.get(run_id, actor):
            return self._result(context, 'paused', 'Saved agent work requires reconciliation; no submission was repeated.')
        session, created, attempt = None, False, 0
        unlink_cancel = lambda: None
        def cancel_adapter(*_):
            if session:
                try:
                    adapter.cancel(session)
                except Exception:
                    pass
        try:
            capabilities = adapter.probe_capabilities() if adapter else None
            if not capabilities or not (capabilities.submit and capabilities.status and capabilities.cancel and capabilities.artifacts):
                reason = capabilities.reason if capabilities else 'No supported adapter configured.'
                raise ValueError(reason or 'Adapter lacks required submit/status/cancel/artifact capabilities')
            if capabilities.live and (not profile.allow_cloud or capabilities.provider != profile.adapter or not capabilities.version):
                raise ValueError('Live adapter identity or cloud consent does not match the approved profile')
            inspector = GitInspector(profile, context.cancellation, deadline)
            baseline = inspector.preflight()
            prompt = scoped_prompt(profile, args['goal'], baseline)
            if context.dry_run:
                return successful_result(run_id, 'project.supervise', 'Dry run: profile and clean Git baseline checked; no agent or tests executed.',
                    (Evidence('project_preview', 'Read-only project preflight', {'baseline': baseline}),), dry_run=True)
            created = self.store.create(run_id, context.metadata.get('plan_id', ''), actor, profile, baseline, prompt)
            if not created:
                return self._result(context, 'paused', 'Duplicate submission blocked; inspect the saved task.')
            self.fault('created', run_id)
            session = adapter.open_session(profile)
            if not isinstance(session, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', session):
                raise ValueError('Unsupported agent session identity')
            unlink_cancel = context.cancellation.add_callback(cancel_adapter)
            self.store.event(run_id, 'session_opened', 0, session_id=session)
            last_sequence = -1
            for attempt in range(profile.max_retries + 1):
                context.cancellation.raise_if_cancelled()
                if time.monotonic() >= deadline:
                    raise ValueError('Project deadline exhausted')
                self.store.event(run_id, 'submission_intent', attempt, {'prompt_hash': fingerprint(prompt),
                    'idempotency_key': f'{run_id}-{attempt}', 'provider': capabilities.provider, 'version': capabilities.version})
                self.fault('submission_intent', run_id)
                operation = adapter.submit if attempt == 0 else adapter.continue_session
                operation(session, prompt, f'{run_id}-{attempt}', context.cancellation)
                self.fault('submitted', run_id)
                for _ in range(128):
                    context.cancellation.raise_if_cancelled()
                    if time.monotonic() >= deadline:
                        raise ValueError('Project deadline exhausted')
                    event = adapter.get_status(session)
                    context.cancellation.raise_if_cancelled()
                    if not isinstance(event.status, AgentStatus) or event.sequence <= last_sequence:
                        raise ValueError('Stale or invalid adapter event')
                    last_sequence = event.sequence
                    metadata = {}
                    if event.retry_after is not None:
                        if not math.isfinite(event.retry_after) or not 0 <= event.retry_after <= 86400:
                            raise ValueError('Invalid adapter retry-after hint')
                        metadata['retry_after_seconds'] = event.retry_after
                    self.store.event(run_id, 'agent_' + event.status.value, attempt, metadata)
                    if event.status in {AgentStatus.QUEUED, AgentStatus.RUNNING}:
                        context.cancellation.wait(.01)
                        continue
                    break
                else:
                    raise ValueError('Agent event budget exhausted')
                if event.status in {AgentStatus.QUOTA, AgentStatus.WAITING_INPUT, AgentStatus.BLOCKED, AgentStatus.UNKNOWN}:
                    review = inspector.review(baseline)
                    report = {**review, **metadata, 'status': event.status.value, 'baseline': baseline, 'next_action': 'Owner review and adapter reconciliation required; no automatic replay.'}
                    self.store.event(run_id, 'paused', attempt, report=report)
                    return self._result(context, 'paused', 'Coding agent paused: ' + event.status.value + '. Work retained; automatic replay is blocked.', report)
                if event.status is not AgentStatus.COMPLETE:
                    raise ValueError('Agent did not complete the scoped task')
                artifacts = adapter.fetch_artifacts(session)
                if len(artifacts) > profile.max_files:
                    raise ValueError('Agent artifact budget exceeded')
                review = inspector.review(baseline)
                if not review['paths']:
                    report = {'status': 'partial', 'baseline': baseline, 'paths': [], 'tests': []}
                    self.store.event(run_id, 'partial', attempt, report=report)
                    return self._result(context, 'partial', 'Agent reported completion, but no repository change was observed.', report)
                tests = inspector.verify_tests()
                after = inspector.review(baseline)
                if after != review:
                    raise ValueError('Repository changed while verification was running')
                passed = len(tests) == len(profile.test_commands) and all(t['passed'] for t in tests)
                report = {**review, 'baseline': baseline, 'tests': tests,
                    'provider': capabilities.provider, 'provider_version': capabilities.version,
                    'status': 'verified' if passed else 'failed', 'attempt': attempt,
                    'claim': 'Approved checks only; this is not proof of an arbitrary natural-language goal.'}
                self.store.event(run_id, 'checked', attempt, report=report)
                self.fault('checked', run_id)
                if passed:
                    # Final status is committed by the registered observer.
                    return self._result(context, 'verified', f'{capabilities.provider} project checks passed: {len(review["paths"])} changed file(s), {sum(t["test_count"] for t in tests)} tests. No commit or push.', report)
                if attempt == profile.max_retries:
                    self.store.event(run_id, 'failed', attempt, report=report)
                    return self._result(context, 'failed', 'Approved tests failed; retry budget exhausted. Changes retained for review.', report)
                if not adapter.probe_capabilities().continuation:
                    raise ValueError('Adapter does not support a scoped follow-up')
                prompt = scoped_prompt(profile, args['goal'], baseline) + '\nObserved failure: ' + json.dumps(tests, sort_keys=True)
                # Never place raw test output or agent messages in a follow-up.
                if inspector.review(baseline) != review:
                    raise ValueError('Repository changed before follow-up')
        except CancelledError:
            if created:
                self.store.event(run_id, 'cancelled', attempt)
            raise
        except Exception as error:
            # Stable local reasons only. Unknown provider errors may contain secrets.
            reason = str(error) if isinstance(error, ValueError) else 'Supervisor or adapter failed; inspect local evidence before retrying.'
            reason = redact_text(reason)
            if created:
                report = {'status': 'failed', 'reason': reason, 'baseline': baseline}
                if isinstance(error, ScopeViolation):
                    report['observed_paths'] = error.paths
                self.store.event(run_id, 'failed', attempt, report=report)
            else:
                report = {'status': 'failed', 'reason': reason}
            return self._result(context, 'failed', reason, report)
        finally:
            unlink_cancel()
            if session and (context.cancellation.cancelled or (created and self.store.get(run_id, actor)['status'] == 'failed')):
                cancel_adapter()

    def verify(self, args, context, result):
        run_id = context.metadata['call_id']
        row = self.store.get(run_id, context.session.actor.user_id)
        profile = self.profiles[args['profile_id']]
        grade = EvidenceGrade.PARTIAL
        report = json.loads(row['report_json']) if row else {}
        if row and row['profile_hash'] == profile_hash(profile) and report.get('status') == 'verified':
            inspector = GitInspector(profile, context.cancellation, time.monotonic() + 5)
            current = inspector.review(row['baseline'])
            grade = EvidenceGrade.CONFIRMED if current['fingerprint'] == report.get('fingerprint') else EvidenceGrade.CONTRADICTED
            self.store.event(run_id, 'verified' if grade is EvidenceGrade.CONFIRMED else 'failed', row['attempt'])
        return VerificationResult(grade, POSTCONDITION, METHOD,
            (Evidence('project_readback', 'Git state rechecked against recorded test evidence', report, source=METHOD),),
            summary='Independent project scope, test and final-state checks.')
