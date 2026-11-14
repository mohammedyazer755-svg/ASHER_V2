"""Conversation intent and document-plan projection into the existing AgentLoop.

This module selects typed tools. It never executes them or grants permissions.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
import re
import threading

from asher.agent.operator_store import safe_task_text, record_checkpoint
from asher.brain.plans import ProposedPlan
from asher.types import GoalIntent, PlanStep, Role, ToolCall


@dataclass
class IdeaContext:
    intent: GoalIntent = GoalIntent.EXECUTE
    brief: str = ''
    notes: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    pending_prd: bool = False


@dataclass(frozen=True)
class GoalTurn:
    intent: GoalIntent
    response: str = ''
    plan: ProposedPlan | None = None
    conversation_only: bool = False
    control: str = ''


class GoalDialogue:
    def __init__(self, store, default_workspace):
        self.store = store
        self.default_workspace = Path(default_workspace)
        self._contexts = OrderedDict()
        self._lock = threading.RLock()

    def _context(self, session_id, scope):
        key = (session_id, scope)
        if key not in self._contexts:
            if len(self._contexts) >= 128:
                self._contexts.popitem(last=False)
            self._contexts[key] = IdeaContext()
        self._contexts.move_to_end(key)
        return self._contexts[key]

    def reply_options(self, session_id, scope, response):
        with self._lock:
            state = self._contexts.get((session_id, scope))
            if state is None or state.intent not in {GoalIntent.IDEATE, GoalIntent.PLAN}:
                return
            options = re.findall(r'^\s*\d+[.)]\s+(.+)$', response, re.MULTILINE)[:8]
            try:
                if options:
                    state.options = [safe_task_text(option, 1000) for option in options]
            except ValueError:
                state.options = []

    def pause(self, session_id):
        with self._lock:
            for (identity, _scope), state in self._contexts.items():
                if identity == session_id:
                    state.intent = GoalIntent.PAUSED
                    state.pending_prd = False

    @staticmethod
    def _plan(tool, args, intent, label):
        step = PlanStep(ToolCall(tool, args), label)
        return GoalTurn(intent, plan=ProposedPlan(label, (step,), provider='personal-operator', intent=intent))

    def route(self, text, session, scope):
        with self._lock:
            return self._route(text, session, scope)

    def _route(self, text, session, scope):
        phrase = text.casefold().strip().rstrip('.,!?')
        project_id = scope or 'default'
        state = self._context(session.session_id, scope)
        record = self.store.get(session.actor.user_id, project_id) if session.actor.role is not Role.GUEST else None

        if phrase in {'what can you do', 'show capabilities', 'list capabilities'}:
            return self._plan('operator.capabilities', {}, GoalIntent.REVIEW, 'Inspect registered tool capabilities')
        if phrase in {'pause', 'pause my project', 'pause my task'}:
            state.intent = GoalIntent.PAUSED
            return GoalTurn(GoalIntent.PAUSED, control='pause')
        if phrase in {'resume', 'resume my task'}:
            return GoalTurn(GoalIntent.RESUME, control='resume')
        for phrases, tool, intent in (
            ({'prepare development phases','prepare the project','prepare my project','prepare phases'}, 'operator.prepare_phases', GoalIntent.EXECUTE),
            ({'review my project','what did you finish while i was away','project debrief'}, 'operator.debrief', GoalIntent.REVIEW),
            ({'resume project documents','reconcile project documents'}, 'operator.reconcile', GoalIntent.RESUME),
            ({'continue development','continue my project','continue the project'}, 'operator.continue_development', GoalIntent.RESUME),
            ({'forget project draft','forget my project draft'}, 'operator.forget', GoalIntent.EXECUTE),
        ):
            if phrase in phrases:
                state.intent = intent
                return self._plan(tool, {'project_id':project_id,
                    'workspace':record['workspace'] if record else '',
                    'checkpoint':record_checkpoint(record)}, intent, text)

        idea = re.match(r"^(?:i have|i've got|i have got) an idea(?: for| about)?\s*[:\-]?\s*(.*)$", text, re.IGNORECASE)
        if idea:
            state.brief = safe_task_text(idea.group(1), 4000) if idea.group(1).strip() else ''
            state.notes = [state.brief] if state.brief else []
            state.options = []
            state.intent = GoalIntent.IDEATE
            state.pending_prd = False
            return GoalTurn(GoalIntent.IDEATE, conversation_only=True)
        choice = re.fullmatch(r'use (?:the )?(first|second|third|fourth|[1-8]) idea', phrase)
        if choice:
            ordinal = {'first':1, 'second':2, 'third':3, 'fourth':4}.get(choice[1])
            index = (ordinal if ordinal is not None else int(choice[1])) - 1
            if index >= len(state.options):
                return GoalTurn(GoalIntent.IDEATE, 'Which idea should I use? Please give its text or the numbered alternatives.')
            state.brief = state.options[index]
            state.notes = [state.brief]
            state.intent = GoalIntent.IDEATE
            return GoalTurn(GoalIntent.IDEATE, f'Selected idea {index+1}: {state.brief}. What requirements should we agree on?')

        create = re.fullmatch(r'(?:create|write|make)\s+(?:(?:its|the|a|this idea.s)\s+)?prd(?:\.md)?(?:\s+for\s+(?:this|the|my)\s+idea)?(?:\s+in\s+(.+))?', text, re.IGNORECASE)
        folder_reply = re.fullmatch(r'(?:use (?:the )?folder|save it in)\s+(.+)', text, re.IGNORECASE)
        if create or (folder_reply and state.pending_prd):
            brief = state.brief or (record['brief']['brief'] if record else '')
            if not brief:
                return GoalTurn(GoalIntent.IDEATE, 'What project idea and agreed requirements should the PRD describe?')
            workspace = create.group(1) if create else folder_reply.group(1)
            if not workspace:
                workspace = record['workspace'] if record else str(self.default_workspace / scope) if scope else ''
            if not workspace:
                state.pending_prd = True
                return GoalTurn(GoalIntent.PLAN, 'Which approved project folder should contain PRD.md? Reply with use folder followed by its full path.')
            workspace = workspace.strip().strip('"')
            title = Path(workspace).name
            requirements = state.notes or (record['brief']['requirements'] if record else [])
            state.intent = GoalIntent.EXECUTE
            state.pending_prd = False
            return self._plan('operator.create_prd', {
                'project_id':project_id, 'workspace':workspace,
                'title':title, 'brief':brief, 'requirements':list(dict.fromkeys(requirements))[:8],
            }, GoalIntent.EXECUTE, 'Create the approved project PRD')

        if phrase in {'make a plan for it','make a plan','plan it','make a plan for this idea'}:
            state.intent = GoalIntent.PLAN
            brief = state.brief or (record['brief']['brief'] if record else '')
            if not brief:
                return GoalTurn(GoalIntent.PLAN, 'What idea should the plan cover?')
            requirements = state.notes or [brief]
            steps = ['Plan for ' + brief, '']
            for index, requirement in enumerate(requirements, 1):
                steps.append(f'{index}. Define and implement {requirement}. Verify the observable requirement before the next milestone.')
            steps.extend(['', 'Deliverables: an approved PRD, scoped implementation and verification evidence.',
                          'Dependencies: approve the workspace and requirements before development.',
                          'Risks: platform, budget and external integration choices need review.',
                          'Execution is waiting for your instruction.'])
            return GoalTurn(GoalIntent.PLAN, '\n'.join(steps))
        if phrase in {'do that','go ahead','execute the plan'} and state.intent in {GoalIntent.IDEATE,GoalIntent.PLAN}:
            return GoalTurn(GoalIntent.PLAN, 'Should I create its PRD or prepare development phases?')

        explicit_action = re.match(r'^(?:open|launch|start|close|send|search|remember|forget|create|write|delete|set|run|use project|leave project)\b', phrase)
        if state.intent in {GoalIntent.IDEATE,GoalIntent.PLAN} and not explicit_action:
            if len(text) <= 1000 and phrase not in {'yes','okay','ok','thanks'}:
                note = safe_task_text(text, 1000)
                state.notes = list(dict.fromkeys(state.notes + [note]))[-8:]
            return GoalTurn(state.intent, conversation_only=True)
        return None
