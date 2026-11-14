"""Approved Markdown workflows, using the existing file and execution policy."""
from __future__ import annotations

import json
from pathlib import Path
import re
import threading

from asher.agent.operator_store import OperatorStore, safe_task_text, record_checkpoint
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolDefinition, successful_result
from asher.types import Evidence, EvidenceGrade, RiskLevel, ToolResult, VerificationResult


METHOD = 'operator.filesystem.sha256'
POSTCONDITION = 'Every approved artifact is a regular allowed file with the exact saved draft contents.'
PROJECT_ID = {'type':'string', 'pattern':r'^[A-Za-z0-9_-]{1,64}$'}


def validated_brief(arguments):
    return {
        'title': safe_task_text(arguments['title'], 160),
        'brief': safe_task_text(arguments['brief'], 4000),
        'requirements': [safe_task_text(value, 1000) for value in arguments['requirements']],
    }


def render_prd(brief):
    requirements = brief['requirements'] or [brief['brief']]
    rows = '\n'.join(f'- FR-{index:02d}: {text}' for index, text in enumerate(requirements, 1))
    checks = '\n'.join(f'- AC-{index:02d}: Demonstrate FR-{index:02d} and record the observed result.'
                       for index in range(1, len(requirements) + 1))
    return (f'# {brief["title"]}\n\n## Objective\n\n{brief["brief"]}\n\n'
            f'## Agreed requirements\n\n{rows}\n\n## Acceptance criteria\n\n{checks}\n\n'
            '## Users and workflow\n\nUse the agreed scope above. Additional user roles and unresolved workflow details require owner review.\n\n'
            '## Constraints\n\nRespect existing permissions, project boundaries, cancellation and privacy settings. '
            'Every claimed result requires observable evidence.\n\n'
            '## Risks and open decisions\n\nConfirm remaining platform, distribution, budget and integration choices before development. '
            'The requirements above are owner discussion notes. Acceptance checks are planned and have not been executed.\n\n'
            '## Provenance\n\nCreated from the selected idea and owner-provided notes after explicit document authorization. '
            'This document can be edited locally. Changed artifacts require reconciliation before continuation.\n')


def render_phases(brief, prd_digest):
    milestones = list(dict.fromkeys(brief['requirements'] or [brief['brief']]))
    milestones.append('Verify the agreed requirements, review risks and prepare an evidence-based handoff.')
    roadmap = [f'# {brief["title"]} roadmap', '', f'Source PRD SHA256 `{prd_digest}`.', '',
               'Milestones follow the agreed requirements. Development has not started.', '']
    ledger = ['# Task ledger', '', '| Phase | State | Evidence required |', '|---|---|---|']
    drafts = {}
    for index, requirement in enumerate(milestones, 1):
        identity = f'PHASE_{index:02d}.md'
        dependency = f'PHASE_{index-1:02d}' if index > 1 else 'Owner-approved scope'
        roadmap.append(f'{index}. {requirement} Depends on {dependency}. Prompt `{identity}`.')
        ledger.append(f'| {index:02d} | NOT STARTED | Reviewed diff and approved verification command |')
        drafts[identity] = (
            f'# {brief["title"]} phase {index:02d}\n\n## Goal\n\n{requirement}\n\n'
            f'## Dependency\n\n{dependency}. Source PRD SHA256 `{prd_digest}`.\n\n'
            '## Scope\n\nRead PRD.md and the existing repository. The owner must select allowed files, '
            'a branch, an installed supported adapter and an immutable verification command before delegation.\n\n'
            '## Verification\n\nInspect the actual diff, reject changes outside scope, run the approved checks, '
            'and report results with evidence. Pause when a required capability is unavailable.\n\n'
            '## Boundaries\n\nUse typed permitted tools. Owner approval is required for consequential actions. '
            'Credentials stay outside prompts and logs. Commit, remote push, publishing and deployment require explicit owner instructions.\n'
        )
    drafts['ROADMAP.md'] = '\n'.join(roadmap) + '\n'
    drafts['TASK_LEDGER.md'] = '\n'.join(ledger) + (
        '\n\nThe SQLite artifact manifest records document verification checkpoints. '
        'These phase rows describe future development. No coding agent has been submitted by this document workflow.\n'
    )
    return drafts


class OperatorTools:
    def __init__(self, database, files, registry):
        self.store = OperatorStore(database)
        self.files = files
        self.registry = registry
        self._lock = threading.RLock()
        self.fault = lambda point, name: None

    def definitions(self):
        scope_schema = {'type':'object', 'properties':{'project_id':PROJECT_ID,
                        'workspace':{'type':'string', 'maxLength':4096},
                        'checkpoint':{'type':'string', 'pattern':r'^(?:[a-f0-9]{64})?$'}},
                        'required':['project_id','workspace','checkpoint'], 'additionalProperties':False}
        create_schema = {'type':'object', 'properties':{
            'project_id':PROJECT_ID,
            'workspace':{'type':'string', 'minLength':1, 'maxLength':4096},
            'title':{'type':'string', 'minLength':1, 'maxLength':160},
            'brief':{'type':'string', 'minLength':1, 'maxLength':4000},
            'requirements':{'type':'array', 'maxItems':8,
                            'items':{'type':'string', 'minLength':1, 'maxLength':1000}},
        }, 'required':['project_id','workspace','title','brief','requirements'], 'additionalProperties':False}
        definitions = []
        for name, description, schema, handler in (
            ('operator.create_prd', 'Create and independently verify an approved project PRD.md without overwrite.', create_schema, self.create_prd),
            ('operator.prepare_phases', 'Create a requirements-derived roadmap, phase prompts and task ledger.', scope_schema, self.prepare_phases),
            ('operator.reconcile', 'Read back the saved project artifacts and complete only matching approved document drafts.', scope_schema, self.reconcile),
        ):
            definitions.append(ToolDefinition(name, description, schema,
                ToolPolicy('private_files', RiskLevel.SENSITIVE), 20, handler, self.preview,
                verifier=self.verify, idempotent=True,
                expected_postcondition=POSTCONDITION, verification_method=METHOD))
        definitions.extend((
            ToolDefinition('operator.continue_development', 'Inspect the document checkpoint and report missing approved coding scope.',
                scope_schema, ToolPolicy('private_files', RiskLevel.SENSITIVE), 10, self.continue_development, self.preview,
                idempotent=True),
            ToolDefinition('operator.debrief', 'Review an actor-scoped project checkpoint with fresh artifact observations.',
                scope_schema, ToolPolicy('private_files', RiskLevel.SENSITIVE), 10, self.debrief, self.preview,
                verifier=self.verify, idempotent=True, expected_postcondition=POSTCONDITION, verification_method=METHOD),
            ToolDefinition('operator.forget', 'Delete retained project drafts and tracking metadata while preserving project files.',
                scope_schema, ToolPolicy('private_memory_write', RiskLevel.SENSITIVE), 10, self.forget, self.preview,
                verifier=self.verify_forgotten, idempotent=True,
                expected_postcondition='The retained project draft is absent from SQLite.', verification_method='operator.sqlite.absent'),
            ToolDefinition('operator.capabilities', 'List policy-visible registered tool contracts and their verification methods.',
                {'type':'object','properties':{},'required':[],'additionalProperties':False},
                ToolPolicy('conversation', RiskLevel.CONVERSATION), 5, self.capabilities,
                lambda args:('registered tools','Inspect available typed tool contracts',{}), idempotent=True),
        ))
        return tuple(definitions)

    @staticmethod
    def preview(arguments):
        return (arguments.get('workspace', arguments['project_id']),
                'Review this project scope and its document data. Existing files are preserved.', dict(arguments))

    def _workspace(self, raw):
        path = Path(raw).expanduser()
        if not path.is_absolute():
            raise ValueError('Choose an absolute approved project folder')
        path = self.files._resolve(str(path))
        if path in self.files.allowed_roots or any(part.casefold() == '.git' or part.casefold().startswith('.venv') for part in path.parts):
            raise ValueError('Choose a project subfolder outside Git metadata and environments')
        return path

    def _artifact_path(self, workspace, name):
        if name not in {'PRD.md','ROADMAP.md','TASK_LEDGER.md'} and not re.fullmatch(r'PHASE_\d{2}\.md', name):
            raise ValueError('Unrecognized document artifact')
        intended = Path(workspace) / name
        if self.files._resolve(str(intended)) != intended:
            raise ValueError('The approved artifact path changed')
        return intended

    def _record(self, arguments, context):
        record = self.store.get(context.session.actor.user_id, arguments['project_id'])
        if record is None:
            raise ValueError('No approved project is saved in this project scope. Create its PRD first.')
        self._check_scope(record, arguments, context)
        if str(self._workspace(record['workspace'])) != record['workspace']:
            raise ValueError('The saved workspace boundary changed')
        return record

    @staticmethod
    def _check_scope(record, arguments, context):
        if context.metadata['tool_name'] != 'operator.create_prd' and (
                arguments.get('checkpoint') != record_checkpoint(record)
                or arguments.get('workspace') != record['workspace']):
            raise ValueError('The approved document checkpoint changed. Review a fresh request before continuation.')

    @staticmethod
    def _failure(context, error):
        return ToolResult(context.metadata['call_id'], context.metadata['tool_name'], False,
                          'failed', str(error), error_code='artifact_conflict')

    def _ensure_directory(self, workspace, context):
        missing = []
        parent = workspace
        while not parent.exists():
            missing.append(parent)
            parent = parent.parent
            if len(missing) > 8:
                raise ValueError('Project nesting exceeds the folder budget')
        for path in reversed(missing):
            result = self.files.mkdir({'path':str(path)}, context)
            if not result.success and not path.is_dir():
                raise ValueError('The approved project directory could not be created')

    def _apply(self, record, context):
        context.cancellation.raise_if_cancelled()
        workspace = self._workspace(record['workspace'])
        self._ensure_directory(workspace, context)
        for item in record['artifacts']:
            context.cancellation.raise_if_cancelled()
            path = self._artifact_path(workspace, item['name'])
            if path.exists():
                if not path.is_file() or self.files._digest(path, context) != item['sha256']:
                    raise ValueError(f'Existing {item["name"]} differs from its approved draft. Review it before continuation.')
            else:
                self.fault('before_write', item['name'])
                result = self.files.write_text({'path':str(path), 'content':item['content']}, context)
                self.fault('after_write', item['name'])
                if not result.success:
                    raise ValueError(f'Could not create {item["name"]}. Existing files were preserved.')
            if self.files._digest(path, context) != item['sha256']:
                raise ValueError('Artifact read-back did not match the approved draft')
            self.store.verified(context.session.actor.user_id, record['project_id'], item['name'])
            self.fault('after_checkpoint', item['name'])
        paths = [str(workspace / item['name']) for item in record['artifacts']]
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
            'Verified project artifacts:\n' + '\n'.join(paths),
            (Evidence('operator_artifacts', 'Approved artifact set processed', {'paths':paths}),))

    def create_prd(self, arguments, context):
        try:
            brief = validated_brief(arguments)
            workspace = self._workspace(arguments['workspace'])
            content = render_prd(brief)
            if context.dry_run:
                return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                    f'Dry run would create {workspace / "PRD.md"}.',
                    (Evidence('dry_run', 'No drafts or files were saved'),), dry_run=True)
            with self._lock:
                context.cancellation.raise_if_cancelled()
                self.store.stage(context.session.actor.user_id, arguments['project_id'], str(workspace), brief,
                    {'PRD.md':content}, 'prd', context.session.session_id, context.request_id)
                self.fault('after_stage', 'PRD.md')
                return self._apply(self._record(arguments, context), context)
        except (OSError, ValueError) as error:
            return self._failure(context, error)

    def prepare_phases(self, arguments, context):
        try:
            with self._lock:
                record = self._record(arguments, context)
                if not self._matches(record, context):
                    raise ValueError('The source PRD or another approved artifact changed. Review it before phase preparation.')
                prd = next(item for item in record['artifacts'] if item['name'] == 'PRD.md')
                drafts = render_phases(record['brief'], prd['sha256'])
                if context.dry_run:
                    return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                        f'Dry run would create {len(drafts)} phase documents.', (Evidence('dry_run','No artifacts changed'),), dry_run=True)
                self.store.stage(context.session.actor.user_id, record['project_id'], record['workspace'], record['brief'],
                    drafts, 'phases', context.session.session_id, context.request_id)
                self.fault('after_stage', 'phases')
                staged = self.store.get(context.session.actor.user_id, record['project_id'])
                # This handler extends the approved PRD manifest with the
                # deterministic phase drafts. Bind verification to that exact
                # expansion; never reuse the now superseded pre-action hash.
                context.metadata['operator_checkpoint'] = record_checkpoint(staged)
                return self._apply(staged, context)
        except (OSError, ValueError, StopIteration) as error:
            return self._failure(context, error)

    def reconcile(self, arguments, context):
        try:
            if context.dry_run:
                return self.debrief(arguments, context)
            with self._lock:
                return self._apply(self._record(arguments, context), context)
        except (OSError, ValueError) as error:
            return self._failure(context, error)

    def _matches(self, record, context):
        for item in record['artifacts']:
            context.cancellation.raise_if_cancelled()
            path = self._artifact_path(record['workspace'], item['name'])
            if not path.is_file() or self.files._digest(path, context) != item['sha256']:
                return False
        return bool(record['artifacts'])

    def verify(self, arguments, context, result):
        try:
            if context.metadata['tool_name'] == 'operator.prepare_phases' and 'operator_checkpoint' in context.metadata:
                arguments = dict(arguments, checkpoint=context.metadata['operator_checkpoint'])
            record = self._record(arguments, context)
            matches = self._matches(record, context)
        except (OSError, ValueError):
            matches = False
        evidence = (Evidence('artifact_readback', 'Fresh artifact hashes checked', {'matches':matches}, source=METHOD),)
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
                                  POSTCONDITION, METHOD, evidence)

    def debrief(self, arguments, context):
        try:
            record = self._record(arguments, context)
            if not self._matches(record, context):
                raise ValueError('Project artifacts are missing or changed. Reconcile the approved drafts before continuing.')
            paths = [str(Path(record['workspace']) / item['name']) for item in record['artifacts']]
            return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                f'Project {record["brief"]["title"]}. Verified document checkpoint:\n' + '\n'.join(paths) +
                '\nDevelopment is NOT STARTED. Next action: review the phase prompt and configure an approved coding profile, files and test command.',
                (Evidence('operator_checkpoint', 'Document checkpoint inspected', {'files':len(paths), 'development_started':False}),),
                dry_run=context.dry_run)
        except (OSError, ValueError) as error:
            return self._failure(context, error)

    def continue_development(self, arguments, context):
        result = self.debrief(arguments, context)
        if not result.success:
            return result
        return ToolResult(context.metadata['call_id'], context.metadata['tool_name'], False, 'failed',
            'BLOCKED. Document checkpoint verified. Development needs an owner-reviewed coding profile with '
            'repository, branch, allowed files, immutable test command and a supported adapter. '
            'Review ROADMAP.md and the next PHASE prompt. No coding session was submitted.',
            evidence=result.evidence, error_code='unsupported_coding_scope')

    def forget(self, arguments, context):
        context.cancellation.raise_if_cancelled()
        record = self.store.get(context.session.actor.user_id, arguments['project_id'])
        if record is not None:
            try:
                self._check_scope(record, arguments, context)
            except ValueError as error:
                return self._failure(context, error)
        if not context.dry_run:
            self.store.forget(context.session.actor.user_id, arguments['project_id'])
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
            'Retained project drafts and tracking metadata were forgotten. Project files remain available to you.',
            (Evidence('draft_forgotten','Project draft deletion requested'),), dry_run=context.dry_run)

    def verify_forgotten(self, arguments, context, result):
        absent = self.store.get(context.session.actor.user_id, arguments['project_id']) is None
        return VerificationResult(EvidenceGrade.CONFIRMED if absent else EvidenceGrade.CONTRADICTED,
            'The retained project draft is absent from SQLite.', 'operator.sqlite.absent',
            (Evidence('draft_absence', 'Scoped draft lookup', {'absent':absent}, source='operator.sqlite.absent'),))

    def capabilities(self, arguments, context):
        capabilities = self.registry.capabilities_for(context.session)
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
            json.dumps(capabilities, ensure_ascii=True),
            (Evidence('registered_capabilities','Policy-visible contracts inspected', {'count':len(capabilities)}),),
            dry_run=context.dry_run)
