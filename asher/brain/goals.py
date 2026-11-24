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
from asher.core.requests import current_request_id
from asher.brain.plans import ProposedPlan, ContactClarification
from asher.brain.deterministic import DeterministicPlanner, editor_project_request
from asher.types import ActionOutcome, GoalIntent, PlanStep, Role, ToolCall


@dataclass
class IdeaContext:
    intent: GoalIntent = GoalIntent.EXECUTE
    brief: str = ''
    notes: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    pending_prd: bool = False
    inspection_goal: str = ''
    inspection_target: str = ''
    pending_contact: ContactClarification | None = None
    message_draft: ContactClarification | None = None
    message_editable: bool = False
    editor: str = ''
    editor_project: str = ''
    awaiting_project: bool = False
    project_unverified: bool = False
    current_goal: str = ''
    goal_outcome: str = ''
    goal_next_action: str = ''
    goal_request_id: str = ''
    chrome_seen: bool = False
    awaiting_chrome: bool = False
    chrome_choices: tuple[dict, ...] = ()


@dataclass(frozen=True)
class GoalTurn:
    intent: GoalIntent
    response: str = ''
    plan: ProposedPlan | None = None
    conversation_only: bool = False
    control: str = ''
    replaces_message: bool = False


class GoalDialogue:
    def __init__(self, store, default_workspace, files=None, *, resolver=None,project_profiles=None):
        self.store = store
        self.default_workspace = Path(default_workspace)
        self.files = files
        self.project_profiles=dict(project_profiles or {})
        self.message_planner = DeterministicPlanner(resolver)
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

    def pause(self, session_id, *, outcome='paused'):
        with self._lock:
            for (identity, _scope), state in self._contexts.items():
                if identity == session_id:
                    state.intent = GoalIntent.PAUSED
                    if state.current_goal:
                        state.goal_outcome=outcome
                        state.goal_next_action='Stopped work is not replayed automatically; reconcile completed effects before retrying.'
                    state.pending_prd = False
                    state.inspection_goal = state.inspection_target = ''
                    state.pending_contact = None
                    state.message_draft = None
                    state.message_editable = False
                    state.editor = state.editor_project = ''
                    state.awaiting_project = state.project_unverified = False
                    state.chrome_seen=state.awaiting_chrome=False
                    state.chrome_choices=()

    def clear(self, session_id, scope):
        with self._lock:
            self._contexts.pop((session_id, scope), None)

    def cancel_inspections(self):
        with self._lock:
            for state in self._contexts.values():
                state.inspection_goal = state.inspection_target = ''
                state.pending_contact = None
                state.message_draft = None
                state.message_editable = False
                state.editor = state.editor_project = ''
                state.awaiting_project = state.project_unverified = False

    def note_clarification(self, session_id, scope, clarification):
        with self._lock:
            self._context(session_id, scope).pending_contact = clarification

    def note_plan(self, session_id, scope, plan):
        """Keep only a local continuation projection; execution remains in AgentLoop."""
        with self._lock:
            state = self._context(session_id, scope)
            state.current_goal = safe_task_text(plan.goal, 4000)
            state.goal_request_id=current_request_id()
            state.goal_outcome = 'planned'
            state.goal_next_action = 'Wait for observed results; dispatch alone is not completion.'
            calls = [step.call for step in plan.steps]
            send = next((call for call in calls if call.tool_name == 'whatsapp.send'),None)
            state.pending_contact = None
            if send is not None and all(call.tool_name in {'whatsapp.prepare','whatsapp.send'} for call in calls):
                state.message_draft = ContactClarification(plan.goal,(),'whatsapp.send',
                    send.arguments['message'],send.arguments['contact'])
                state.message_editable = True
            elif calls:
                state.message_draft = None
                state.message_editable = False
            for call in calls:
                if call.tool_name == 'app.open_project':
                    state.editor = call.arguments['app_name']
                    state.editor_project = call.arguments['project']

    def observe(self, session_id, scope, updates):
        with self._lock:
            state = self._contexts.get((session_id,scope))
            if state is None:
                return
            for update in updates:
                if state.goal_request_id and update.request_id and update.request_id!=state.goal_request_id:
                    continue
                if state.current_goal and update.outcome is not None:
                    state.goal_outcome = update.outcome.value
                    state.goal_next_action = {
                        'verified': 'Requested tool postconditions were observed.',
                        'dry_run': 'Run with live actions enabled to observe real effects.',
                        'dispatched_unverified': 'Observe or reconcile the requested result before another attempt.',
                        'waiting_owner': 'Review the exact pending action in Confirmations.',
                        'paused': 'Resume the existing task; do not submit a duplicate.',
                        'cancelled': 'Cancelled work will not be replayed automatically.',
                        'failed': 'Inspect the failure and reconcile any uncertain effects before retrying.',
                    }.get(state.goal_outcome, 'Inspect the current task status.')
                result = update.result
                if result is not None and result.tool_name=='app.chrome_profiles' and result.outcome is ActionOutcome.VERIFIED:
                    rows=next((e.data.get('profiles',[]) for e in result.evidence if e.kind=='chrome_profiles'),[])
                    state.chrome_choices=tuple(rows)
                    state.awaiting_chrome=bool(rows)
                if result is not None and result.tool_name == 'app.open_project':
                    state.project_unverified = result.outcome not in {ActionOutcome.VERIFIED,ActionOutcome.DRY_RUN}
                    if result.error_code == 'project_unavailable':
                        state.awaiting_project = True
                if (result is not None and result.tool_name == 'whatsapp.send'
                        and result.outcome is not ActionOutcome.WAITING_OWNER):
                    # Once a send has run, even an uncertain failure needs reconciliation.
                    state.message_editable = False

                if update.outcome in {ActionOutcome.FAILED,ActionOutcome.CANCELLED}:
                    state.message_editable = False

    def summary(self, session_id, scope):
        """Session-local projection; durable truth remains in the job journal."""
        with self._lock:
            state = self._contexts.get((session_id, scope))
            if state is None: return ''
            if state.awaiting_chrome:
                return 'Goal: open Chrome with a chosen existing profile.\nStatus: waiting_owner\nNext: choose a listed profile in the local owner workspace. This profile-selection flow has not launched Chrome.'
            if state.current_goal:
                return f'Goal: {state.current_goal}\nStatus: {state.goal_outcome}\nNext: {state.goal_next_action}'
            if state.inspection_goal:
                return f'Goal: {state.inspection_goal}\nNext: provide the exact approved folder path.'
            if state.awaiting_project:
                return f'Goal: open a project in {state.editor}.\nNext: provide its project folder.'
            if state.brief:
                return f'Idea: {state.brief}\nState: {state.intent.value}. Execution needs your instruction.'
            return ''

    def can_observe_editor(self,session_id,scope):
        with self._lock:
            state=self._contexts.get((session_id,scope))
            return bool(state and state.editor and state.editor_project and state.project_unverified)

    def project_summary(self,session_id,scope):
        with self._lock:
            state=self._contexts.get((session_id,scope))
            if state is None:return ''
            target=state.editor_project or state.inspection_target
            if target:
                return ('Last requested project target in this conversation: '+target+
                    '\nLast recorded task outcome: '+(state.goal_outcome or 'not observed')+
                    '. This does not establish the current foreground editor or ongoing work.')
            if state.brief:return 'Project idea in this conversation: '+state.brief
            return ''

    def restore_notes(self,session_id,scope,summary):
        with self._lock:
            state=self._context(session_id,scope)
            state.current_goal=safe_task_text(summary.splitlines()[0].removeprefix('Goal: '),1000)
            state.goal_outcome='restored_needs_review'
            state.goal_request_id=current_request_id()
            state.goal_next_action='Reconcile the saved notes with Tasks before acting. No action was replayed.\nSaved notes:\n'+safe_task_text(summary,3000)

    def note_blocked(self, session_id, scope, goal, next_action):
        with self._lock:
            state=self._context(session_id,scope)
            state.current_goal=safe_task_text(goal,4000)
            state.goal_request_id=current_request_id()
            state.goal_outcome='blocked'
            state.goal_next_action=next_action

    def _message_correction(self, text, state):
        pending = state.pending_contact or (state.message_draft if state.message_editable else None)
        if pending is None or pending.tool != 'whatsapp.send':
            return None
        match = re.fullmatch(r'(?:(?:actually|instead)[, ]+)?(?:change (?:the )?message to|(?:the )?message (?:is|should be))\s+(.+)',text,re.I|re.S)
        recipient = re.fullmatch(r'(?:(?:actually|instead)[, ]+)?(?:send it to|(?:the )?recipient (?:is|should be)|use contact)\s+(.+)',text,re.I|re.S)
        if match is None and recipient is None:
            return None
        contact = recipient[1].strip() if recipient else pending.recipient
        message = match[1] if match else pending.message
        if contact:
            # Preserve literal message text; resolve only the recipient slot.
            plan = self.message_planner.message_for_contact(pending.goal,contact,message)
        else:
            plan = ProposedPlan(pending.goal,response='Who is the recipient of this WhatsApp message? Give the full contact name.',
                clarification=ContactClarification(pending.goal,(),'whatsapp.send',message))
        state.pending_contact = plan.clarification
        return GoalTurn(GoalIntent.EXECUTE,plan=plan,replaces_message=True)

    def _contact_answer(self, text, state, literal_text=None):
        pending = state.pending_contact
        if pending is None:
            return None
        if pending.tool == 'whatsapp.send' and not pending.candidates:
            # Short answers fill one missing slot, never approve an external send.
            if re.match(r'^(?:open|launch|start|close|focus|send|search|find|pause|resume|stop|cancel|remember|forget|use project|leave project|what|why|how)\b',text,re.I):
                return None
            if pending.recipient:
                message = re.sub(r'^(?:the message is|message should be|saying)\s+', '', literal_text or text,flags=re.I)
                plan = self.message_planner.message_for_contact(pending.goal,pending.recipient,message)
            else:
                answer = re.sub(r'^(?:to|use|i meant)\s+', '', text,flags=re.I).strip().rstrip('.!?')
                plan = self.message_planner.message_for_contact(pending.goal,answer,pending.message)
            state.pending_contact = plan.clarification
            return GoalTurn(GoalIntent.EXECUTE,plan=plan)
        answer = text.casefold().strip().rstrip('.!?')
        answer = re.sub(r'^(?:(?:actually|instead)[, ]+)?(?:use|choose|i meant)\s+', '', answer)
        ordinal = {'the first one':0,'first one':0,'1':0,'the second one':1,'second one':1,'2':1}.get(answer)
        chosen = (pending.candidates[ordinal] if ordinal is not None and ordinal < len(pending.candidates) else
                  next((name for name in pending.candidates if name.casefold() == answer), None))
        if chosen is not None:
            state.pending_contact = None
            return GoalTurn(GoalIntent.EXECUTE, plan=DeterministicPlanner.resolve_contact_reply(pending,chosen))
        if re.fullmatch(r'(?:the )?(?:first|second|third|fourth) one|\d+',answer) or re.match(
                r'^(?:(?:actually|instead)[, ]+)?(?:use|choose|i meant)\s+',text,re.I):
            return GoalTurn(GoalIntent.EXECUTE,
                'Please choose '+ ' or '.join(pending.candidates)+', or cancel the pending message.')
        if re.match(r'^(?:send|ask|tell|search|find)\b', answer):
            state.pending_contact = None
        return None

    def _editor_turn(self, text, state):
        request = editor_project_request(text)
        phrase = text.casefold().strip().rstrip('.!?')
        editor_only = re.fullmatch(r'(?:open|launch|start)\s+(?:the\s+)?(antigravity|vs code|visual studio code)[.!?]*',text,re.I)
        if editor_only:
            state.editor = 'Antigravity' if editor_only[1].casefold() == 'antigravity' else 'Visual Studio Code'
            state.editor_project = ''
            state.awaiting_project = state.project_unverified = False
            return None
        if request is not None:
            state.editor, target = request
        elif state.editor and phrase in {'continue opening the project','check the project','is the project open'} and state.editor_project:
            return self._plan('app.open_project',{'app_name':state.editor,'project':state.editor_project,'verify_only':True},
                              GoalIntent.REVIEW,'Observe the requested editor project without relaunching')
        elif state.editor:
            followup = re.fullmatch(r'(?:now[, ]+)?(?:open|load)\s+(?:the\s+)?(?:project|folder)(?:\s+(?:named|called))?(?:\s+(.+))?',text,re.I)
            trailing = re.fullmatch(r'(?:now[, ]+)?(?:open|load)\s+(?:the\s+)?(.+?)\s+project[.!?]*',text,re.I)
            reference = phrase in {'open it','open that folder','load that project'}
            if followup or trailing:
                target = (followup[1] if followup else trailing[1]) or ''
            elif reference:
                target = state.inspection_target or state.editor_project
            elif state.awaiting_project and re.fullmatch(r'[\w .:\\/\-"\']{1,200}',text) and not re.match(
                    r'^(?:pause|resume|what|why|how|open|send|search|tell|show|remember|forget|make|create|use project)\b',phrase):
                target = text
            else:
                return None
        else:
            return None
        target = target.strip().strip('"\'')
        if target.casefold().rstrip('.!?') in {'it','this','this project','that project','current project'}:
            known = state.inspection_target or state.editor_project
            # Preserve the existing explicit current-repository aliases; "it"
            # and "that project" still require a conversational referent.
            target = known or (target if target.casefold() in {'this','this project','current project'} else '')
        if not target:
            state.awaiting_project = True
            return GoalTurn(GoalIntent.EXECUTE,f'Which project folder should I open in {state.editor}? Give its configured name or exact path.')
        if not Path(target).is_absolute():
            target = target.rstrip('.!?')
        state.editor_project, state.awaiting_project = target, False
        return self._plan('app.open_project',{'app_name':state.editor,'project':target},
                          GoalIntent.EXECUTE,f'Open {target} in {state.editor}')

    def _inspection(self, text, state):
        phrase = text.casefold().strip().rstrip('.,!?')
        start = re.fullmatch(
            r'(?:(?:asher[, ]+)|(?:(?:can|could|would) you\s+))?'
            r'(?:please\s+)?(?:inspect|examine|understand|look at)\s+'
            r'(?:(?:your|my|the|this)\s+)?(?:(?:own|existing)\s+)?'
            r'(?:project|code\s*base|folder)(?:\s+(?:in|at|named|called))?\s*(.*?)', text.strip().rstrip('?!'), re.I)
        correction = re.fullmatch(
            r'(?:(?:actually|instead)[, ]+)?(?:the\s+)?(?:(?:project\s+)?folder(?:\s+name)?\s+(?:is|is now)|use folder)\s+(.+)', text, re.I)
        referential = phrase in {'open it', 'inspect it', 'understand it', 'continue inspecting',
                                'just open it and understand what it is', 'open it and understand what it is'}
        if start:
            state.inspection_goal = text
            state.inspection_target = start[1].strip().strip('"\'')
            if state.inspection_target == '.':
                state.inspection_target = ''
        elif state.inspection_goal and correction:
            state.inspection_target = correction[1].strip().strip('"\'')
        elif state.inspection_goal and Path(text.strip().strip('"\'')).is_absolute():
            state.inspection_target = text.strip().strip('"\'')
        elif state.inspection_goal and not state.inspection_target and re.fullmatch(r'[\w .:\\/\-"\']{1,200}', text):
            if re.match(r'^(?:pause|resume|what|why|how|open|send|search|tell|show|remember|forget|make|create|use project)\b', phrase):
                return None
            state.inspection_target = text.strip().strip('"\'')
        elif not (state.inspection_goal and referential):
            return None
        state.intent = GoalIntent.REVIEW
        if not state.inspection_target:
            return GoalTurn(GoalIntent.REVIEW, 'Which folder should I inspect? Give its name under an approved root or its full path.')
        if self.files is None:
            return GoalTurn(GoalIntent.REVIEW, 'Project inspection is unavailable in this runtime.')
        raw = state.inspection_target
        if not Path(raw).is_absolute():
            raw = raw.rstrip('.!?')
        path = Path(raw).expanduser()
        if not path.is_absolute():
            compact = lambda value: re.sub(r'\s+', '', value.casefold())
            candidates = {root for root in self.files.allowed_roots if compact(root.name) == compact(raw)}
            candidates.update(root / raw for root in self.files.allowed_roots if (root / raw).is_dir())
            if len(candidates) != 1:
                return GoalTurn(GoalIntent.REVIEW,
                    f'I am still inspecting {raw}. Please give its exact folder path under an approved root.')
            path = candidates.pop()
        state.inspection_target = str(path)
        return self._plan('files.inspect_project', {'path':str(path)}, GoalIntent.REVIEW,
                          f'Inspect the requested project folder {path.name}')

    @staticmethod
    def _plan(tool, args, intent, label):
        step = PlanStep(ToolCall(tool, args), label)
        return GoalTurn(intent, plan=ProposedPlan(label, (step,), provider='personal-operator', intent=intent))

    def _chrome_turn(self,text,state):
        phrase=text.casefold().strip().rstrip('.!?')
        lists={'show chrome profiles','list chrome profiles','show chrome accounts','list chrome accounts',
            'choose a chrome profile','choose a chrome account','open chrome and let me choose an account',
            'open chrome and let me choose a profile','open chrome and choose an account',
            'open chrome and choose a profile','open chrome with another account','open chrome with a different account'}
        choose=re.fullmatch(r'(?:open|launch|start) (?:google )?chrome (?:and )?(?:(?:let me )?(?:choose|select)|ask me(?: to choose)?)(?: (?:which|an?|the))? (?:account|profile)(?: to (?:use|open))?',phrase)
        different=re.fullmatch(r'(?:open|launch|start) (?:google )?chrome (?:with|using|in) (?:a )?(?:different|another) (?:account|profile)',phrase)
        if phrase in lists or choose or different or state.chrome_seen and phrase in {'which account','which profile','choose an account',
                'choose a profile','select an account','let me choose an account','use another account',
                'select which account','select which account to open','which account to use'}:
            state.chrome_seen=state.awaiting_chrome=True;state.chrome_choices=()
            return self._plan('app.chrome_profiles',{},GoalIntent.REVIEW,'Choose an existing Chrome profile')
        match=re.fullmatch(r'(?:open|launch|start)\s+(?:google\s+)?chrome\s+(?:with|using|in|into|on)\s+(?:my\s+|the\s+)?(?:(?:profile|account)\s+)?(.+)',text,re.I)
        if match is None:match=re.fullmatch(r'(?:open|launch|start)\s+(?:google\s+)?chrome\s+(?:profile|account)\s+(.+)',text,re.I)
        if match is None:
            reverse=re.fullmatch(r'open\s+(.+?)\s+chrome',text,re.I)
            if reverse and reverse[1].casefold() not in {'google','the'} and not re.search(r'\b(?:and|then)\b',reverse[1],re.I):match=reverse
        if match is None and state.chrome_seen:
            match=re.fullmatch(r'(?:use|select|switch to)\s+(?:my\s+|the\s+)?(.+?)\s+(?:account|profile)',text,re.I)
        if match:
            target=match[1].strip().strip('"\'')
            target=re.sub(r'\s+(?:account|profile)[.!?]*$','',target,flags=re.I)
            if not target or len(target)>254:return GoalTurn(GoalIntent.REVIEW,'Give one existing Chrome profile name or ask to choose a Chrome profile.')
            previous=[r for r in state.chrome_choices if target.casefold() in {r['name'].casefold(),r['directory'].casefold()}]
            if len(previous)>1:return GoalTurn(GoalIntent.REVIEW,'That label is shared by multiple listed profiles. Choose an exact profile directory.')
            args={'profile':previous[0]['directory'],'expected_identity':previous[0]['identity']} if len(previous)==1 else {'profile':target}
            state.chrome_seen=True;state.awaiting_chrome=False;state.chrome_choices=()
            return self._plan('app.open_chrome_profile',args,GoalIntent.EXECUTE,'Open the requested Chrome profile')
        if state.awaiting_chrome:
            choice=re.sub(r'^(?:use|choose|select|open)\s+(?:the\s+)?','',phrase)
            answer=re.sub(r'^(?:the\s+)|(?:\s+one)$','',choice)
            index={'first':0,'second':1,'third':2,'fourth':3}.get(answer)
            if answer.isdecimal():index=int(answer)-1
            rows=list(state.chrome_choices)
            if index is not None:matches=[rows[index]] if 0<=index<len(rows) else []
            else:matches=[r for r in rows if choice.strip('"\'') in {r['name'].casefold(),r['directory'].casefold()}]
            if len(matches)==1:
                selected=matches[0];state.awaiting_chrome=False;state.chrome_choices=()
                return self._plan('app.open_chrome_profile',{'profile':selected['directory'],
                    'expected_identity':selected['identity']},GoalIntent.EXECUTE,'Open the selected Chrome profile')
            if not re.match(r'^(?:open|launch|close|send|search|what|why|how|create|save|remember|forget|show|list|pause|resume)\b',phrase):
                return GoalTurn(GoalIntent.REVIEW,'Choose one of the listed Chrome profile labels or directory names in the local owner workspace. No profile was selected.')
            state.awaiting_chrome=False;state.chrome_choices=()
        if re.fullmatch(r'(?:open|launch|start)\s+(?:google\s+)?chrome',phrase):state.chrome_seen=True
        return None

    def route(self, text, session, scope, *, literal_text=None):
        with self._lock:
            return self._route(text, session, scope,literal_text=literal_text)

    def _route(self, text, session, scope, *, literal_text=None):
        delegation=re.fullmatch(r'delegate to profile ([A-Za-z0-9_-]{1,64}):\s*(.{1,2000})',text,re.I|re.S)
        if delegation:
            identity=delegation[1]
            if identity not in self.project_profiles:
                return GoalTurn(GoalIntent.EXECUTE,'That coding profile is not configured. Review the repository, branch, allowed files and test command locally first.')
            goal=safe_task_text(delegation[2],2000)
            return self._plan('project.supervise',{'profile_id':identity,'goal':goal},GoalIntent.EXECUTE,
                              'Review scoped coding delegation for '+identity)
        phrase = text.casefold().strip().rstrip('.,!?')
        project_id = scope or 'default'
        state = self._context(session.session_id, scope)
        record = self.store.get(session.actor.user_id, project_id) if session.actor.role is not Role.GUEST else None

        chrome=self._chrome_turn(text,state)
        if chrome is not None:return chrome

        correction = self._message_correction(text,state)
        if correction is not None:
            return correction
        contact_answer = self._contact_answer(text,state,literal_text)
        if contact_answer is not None:
            return contact_answer

        editor = self._editor_turn(text,state)
        if editor is not None:
            return editor

        inspection = self._inspection(text, state)
        if inspection is not None:
            return inspection

        if phrase in {'what can you do', 'show capabilities', 'list capabilities'}:
            return self._plan('operator.capabilities', {}, GoalIntent.REVIEW, 'Inspect registered tool capabilities')
        if phrase in {'pause', 'pause my project', 'pause my task'}:
            state.intent = GoalIntent.PAUSED
            state.pending_contact = None
            state.message_draft = None
            state.message_editable = False
            state.editor = state.editor_project = ''
            state.awaiting_project = state.project_unverified = False
            state.inspection_goal = state.inspection_target = ''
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

        explicit_action = re.match(
            r'^(?:open|launch|start|close|send|search|remember|forget|create|write|delete|set|run|'
            r'focus|switch to|volume|mute|unmute|take a screenshot|capture|list windows|show windows|'
            r'check my laptop|check system performance|show system resources|system status|'
            r'what time is it|what is the time|what is the date|what day is it|'
            r'why is my (?:laptop|computer) slow|use project|leave project)\b', phrase)
        if state.intent in {GoalIntent.IDEATE,GoalIntent.PLAN} and not explicit_action:
            if len(text) <= 1000 and phrase not in {'yes','okay','ok','thanks'}:
                note = safe_task_text(text, 1000)
                if note not in state.notes and len(state.notes) >= 8:
                    return GoalTurn(state.intent, 'Eight requirements are already captured. Please consolidate them before adding another.')
                state.notes = list(dict.fromkeys(state.notes + [note]))
            return GoalTurn(state.intent, conversation_only=True)
        return None
