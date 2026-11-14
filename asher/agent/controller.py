"""High-level companion controller shared by CLI and desktop UI."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import re
import threading
from typing import Any

from asher.agent.loop import AgentLoop, ExecutionUpdate
from asher.agent.jobs import JobStore, JobBlocked
from asher.brain.deterministic import ContactResolver, DeterministicPlanner
from asher.brain.plans import as_execution_plan
from asher.brain.providers import HybridPlanner, OllamaProvider, OpenAIResponsesProvider, GroqResponsesProvider, GeminiProvider
from asher.brain.routing import ReasoningPolicy, ReasoningRoute, ReasoningMode
from asher.config import AsherConfig
from asher.core.cancellation import EmergencyStop, CancellationToken
from asher.core.requests import RequestManager, RequestContext, request_scope, traced_request, current_request_id, check_request, cancellable_call, traced_continuation
from asher.core.state import AssistantState
from asher.core.redaction import contains_prohibited_secret, redact_text
from asher.memory.retrieval import MemoryRetriever
from asher.memory.store import MemoryStore
from asher.memory.store import project_scope
from asher.memory.working import WorkingMemory
from asher.preferences import PreferenceEvent, PreferenceStore
from asher.brain.personality import infer_emotional_context
from asher.security.audit import AuditLog
from asher.security.sessions import SessionManager
from asher.security.strong_auth import StrongAuthenticator, WindowsHelloAuthenticator
from asher.security.users import UserStore, guest_actor
from asher.storage import Database
from asher.tools.catalog import build_registry
from asher.types import ActionOutcome, Actor, AuthMethod, Role, SessionContext, ToolCall, PlanStep, ExecutionPlan, GoalIntent
from asher.brain.goals import GoalDialogue


@dataclass(frozen=True)
class CompanionReply:
    text: str
    updates: tuple[ExecutionUpdate, ...] = ()
    offline: bool = True
    provider: str = "deterministic"
    confirmation_id: str | None = None
    request_id: str = ""
    memory_refs: tuple[dict[str, Any], ...] = ()
    route: ReasoningRoute | None = None
    intent: GoalIntent | None = None

    @property
    def outcome(self) -> ActionOutcome | None:
        return self.updates[-1].outcome if self.updates else None


@dataclass(frozen=True)
class _PreferenceCandidate:
    user_text: str
    assistant_text: str
    provider: str
    offline: bool
    confirmation_required: bool
    tool_names: tuple[str, ...] = ()
    project_id: str = ''


class CompanionController:
    def __init__(
        self,
        config: AsherConfig | None = None,
        *,
        database: Database | None = None,
        contact_resolver: ContactResolver | None = None,
        strong_authenticator: StrongAuthenticator | None = None,
        project_profiles=(),
        coding_adapters=None,
    ) -> None:
        self.config = config or AsherConfig.load()
        self.config.runtime.ensure()
        self.database = database or Database(self.config.runtime.database)
        self.memory_store = MemoryStore(self.database)
        self.memory_retriever = MemoryRetriever(self.memory_store)
        self.preference_store = PreferenceStore(self.database)
        self.working_memory = WorkingMemory()
        self.audit = AuditLog(self.config.runtime.audit_log)
        self.users = UserStore(self.database)
        self.owner = self.users.ensure_owner(self.config.owner_name)
        self.sessions = SessionManager(self.config.session_minutes)
        self._desktop_blocked = False
        self.desktop_generation = 0
        self._desktop_monitor = None
        self._desktop_lock = threading.RLock()
        self.resolver = contact_resolver or _load_contact_resolver()
        self.registry = build_registry(self.config, self.database, contact_resolver=self.resolver,
                                       project_profiles=project_profiles, coding_adapters=coding_adapters)
        self.goal_dialogue = GoalDialogue(self.registry.operator_tools.store, self.config.runtime.root / 'projects')
        self.registry.policy.session_validator = self._active_session
        self._emergency_stop = EmergencyStop()
        # A caller can inject Windows Hello (or another OS-bound verifier),
        # but the secure default is explicit denial rather than treating a
        # boolean CLI/UI flag as proof of device authentication.
        # Windows Hello is the production default. Its adapter fails closed
        # when the optional WinRT binding or a configured device credential is
        # unavailable; tests and deployments may inject another OS-bound
        # authenticator explicitly.
        self.strong_authenticator = strong_authenticator or WindowsHelloAuthenticator()
        self.jobs = JobStore(self.database)
        self.registry.project_supervisor.store.reconcile_jobs()
        self.registry.project_supervisor.reconcile_sessions()
        self.loop = AgentLoop(self.registry, self.registry.confirmations, self.audit, emergency_stop=self._emergency_stop, jobs=self.jobs)
        self.planner = HybridPlanner(
            DeterministicPlanner(self.resolver),
            self.registry,
            openai=(GeminiProvider(self.config.gemini_model) if self.config.cloud_provider == 'gemini'
                    else GroqResponsesProvider(self.config.groq_model) if self.config.cloud_provider == 'groq'
                    else OpenAIResponsesProvider(self.config.openai_routine_model, reasoning_model=self.config.openai_reasoning_model))
                    if self.config.cloud_reasoning_configured else None,
            ollama=OllamaProvider(
                self.config.ollama_url,
                self.config.ollama_model,
                offline=self.config.ollama_local,
            ),
            policy=ReasoningPolicy(mode=self.config.reasoning_mode, cloud_approved=self.config.allow_cloud_reasoning),
            online_enabled=self.config.allow_cloud_reasoning,
        )
        # Continuation hints are authentication-session scoped. A controller-
        # global "last contact" could otherwise leak a private name from an
        # owner turn into a trusted user's pronoun-based request.
        self._requests = RequestManager()
        self._context_lock = threading.RLock()
        self._session_context: dict[str, dict[str, str]] = {}
        self._session_projects: dict[str, str] = {}
        self._preference_lock = threading.RLock()
        self._preference_candidates: dict[str, _PreferenceCandidate] = {}
        from asher.companion.service import CompanionService
        self.phone_companion = CompanionService(self)

    def create_owner_session(self, method: AuthMethod = AuthMethod.LOCAL_UI, *, desktop_generation: int | None = None) -> SessionContext:
        with self._desktop_lock:
            if self._desktop_blocked or (desktop_generation is not None and desktop_generation != self.desktop_generation):
                raise PermissionError('Windows desktop is locked or unavailable')
            return self.sessions.create(self.owner, method)

    @property
    def desktop_blocked(self):
        return self._desktop_blocked

    def desktop_session_changed(self, blocked: bool, reason: str) -> None:
        """Trusted OS lifecycle input, never exposed as a model/tool operation.

        No background grant exists yet: lock stops all work conservatively.
        Unlock only removes the OS gate; it never restores a session or approval.
        """
        with self._desktop_lock:
            self.desktop_generation += 1
            self._desktop_blocked = bool(blocked)
            if blocked:
                self.sessions.clear()
                self.registry.confirmations.cancel_all()
                self.registry.cancel_active('Windows desktop unavailable')
                self._requests.cancel()
                self.loop.cancel('Windows desktop unavailable; fresh authorization required')
                with self._context_lock:
                    self._session_context.clear()
                    self._session_projects.clear()
                with self._preference_lock:
                    self._preference_candidates.clear()
            self.audit.append('desktop_session_boundary', outcome='blocked' if blocked else 'reauthentication_required',
                              details={'reason': reason if reason in {'session_locked','session_unlocked','session_disconnected','desktop_unavailable','monitor_started','monitor_stopped'} else 'desktop_unavailable'})
            self.loop.states.transition(AssistantState.LOCKED,
                'Windows desktop unavailable' if blocked else 'Windows unlocked; authenticate again. Previous actions were not resumed.')

    def start_session_monitor(self):
        from asher.security.desktop_session import WindowsSessionMonitor
        if self._desktop_monitor is None:
            self._desktop_monitor = WindowsSessionMonitor(self.desktop_session_changed)
            self._desktop_monitor.start()
        return self._desktop_monitor

    def close(self):
        self.phone_companion.close()
        if self._desktop_monitor is not None:
            self._desktop_monitor.close()
        self.registry.cancel_active('ASHER closed')
        self.loop.cancel('ASHER closed')

    def active_project(self, session: SessionContext) -> str:
        active = self._resolve_session(session)
        if active is None:
            raise PermissionError('Authenticate before accessing project context')
        with self._context_lock:
            return self._session_projects.get(active.session_id, '')

    def select_project(self, session: SessionContext, project_id: str = '') -> str:
        active = self._resolve_session(session)
        if active is None or active.actor.role is not Role.OWNER:
            raise PermissionError('Only the authenticated owner can select project memory scope')
        if self.loop.active is not None:
            raise RuntimeError('Finish or cancel the active plan before changing project scope')
        if self._requests.busy and current_request_id() != self._requests.latest.request_id:
            raise RuntimeError('Wait for the current request before changing project scope')
        scope = project_scope(project_id)
        with self._context_lock:
            if len(self._session_projects) >= 128 and active.session_id not in self._session_projects:
                self._session_projects.pop(next(iter(self._session_projects)))
            self._session_projects[active.session_id] = scope
            self._session_context.pop(active.session_id, None)
        with self._preference_lock:
            self._preference_candidates.pop(active.session_id, None)
        self.audit.append('project_memory_scope', actor_id=active.actor.user_id,
                          session_id=active.session_id, outcome='selected', details={'project_id': scope})
        return scope

    def recall_project(self, session, query, *, include_global=False):
        active = self._resolve_session(session)
        if active is None or active.actor.role is not Role.OWNER:
            raise PermissionError('Only the owner may explicitly recall project/global memory')
        return self.memory_retriever.retrieve(active.actor, owner_id=active.actor.user_id,
            project_id=self.active_project(active), query=query, include_global=include_global)

    def project_outcome_draft(self, session, run_id):
        from asher.memory.outcomes import outcome_draft
        active = self._resolve_session(session)
        if active is None or active.actor.role is not Role.OWNER:
            raise PermissionError('Authenticate as owner before reviewing task evidence')
        return outcome_draft(self.database, active.actor.user_id, self.active_project(active), run_id)

    def propose_outcome_memory(self, session, run_id):
        draft = self.project_outcome_draft(session, run_id)
        return self.loop.start(ExecutionPlan('Save reviewed historical project checks',
            (PlanStep(ToolCall('memory.capture_outcome', draft), 'Review task evidence'),)),
            session, dry_run=self.config.dry_run)

    @property
    def emergency_stopped(self) -> bool:
        """Whether the process-wide stop latch is active."""

        return self._emergency_stop.latched

    def create_voice_session(self, actor: Actor, *, suspicious: bool = False) -> SessionContext:
        """Create a voice-authenticated session for an explicitly identified actor.

        A missing VoiceGuard decision must become a guest session at the caller;
        silently defaulting an absent actor to the owner would turn an integration
        mistake into an authorization bypass.
        """

        if actor.role is Role.GUEST:
            raise ValueError("Guest voice access must use create_guest_session()")
        return self.sessions.create(actor, AuthMethod.VOICE, suspicious=suspicious)

    def create_shared_voice_session(self) -> SessionContext:
        import os
        if os.getenv("ASHER_SHARED_VOICE", "0") != "1":
            raise PermissionError("Shared microphone mode is not enabled")
        session = self.sessions.create(guest_actor(), AuthMethod.SHARED_LOCAL)
        self.audit.append("shared_voice_session", actor_id="guest", session_id=session.session_id,
                          outcome="Shared microphone: speaker identity not verified")
        return session

    def create_guest_session(self) -> SessionContext:
        return self.sessions.create(guest_actor(), AuthMethod.NONE)

    def _resolve_session(self, session: SessionContext) -> SessionContext | None:
        if self._desktop_blocked:
            return None
        current = self.sessions.get(session.session_id)
        if current is None or current != session:
            return None
        if current.auth_method is AuthMethod.SHARED_LOCAL:
            import os
            if os.getenv("ASHER_SHARED_VOICE", "0") != "1":
                return None
        actor = self.users.get(current.actor.user_id)
        if session.actor.role is Role.GUEST:
            return current if current.actor.user_id == "guest" and current.actor.role is Role.GUEST else None
        if actor is None or actor != current.actor:
            return None
        return current

    def _active_session(self, session: SessionContext) -> bool:
        return self._resolve_session(session) is not None

    @property
    def preference_learning_enabled(self) -> bool:
        return self.preference_store.enabled

    def configure_preference_learning(
        self,
        session: SessionContext,
        *,
        enabled: bool,
    ) -> None:
        active = self._resolve_session(session)
        if active is None:
            raise PermissionError("Authenticate again before changing PreferenceCore settings")
        if active.actor.role is not Role.OWNER or active.actor.user_id != self.owner.user_id:
            raise PermissionError("Only the owner can configure PreferenceCore")
        self.preference_store.configure(enabled=enabled)
        if not enabled:
            with self._preference_lock:
                self._preference_candidates.clear()
        self.audit.append(
            "preference_learning_setting",
            actor_id=active.actor.user_id,
            session_id=active.session_id,
            outcome="enabled" if enabled else "disabled",
        )

    def list_preference_events(
        self,
        session: SessionContext,
        *,
        limit: int = 500,
    ) -> tuple[PreferenceEvent, ...]:
        active = self._resolve_session(session)
        if active is None:
            raise PermissionError("Authenticate again before reading PreferenceCore data")
        return self.preference_store.list_events(
            active.actor,
            owner_id=self.owner.user_id,
            limit=limit,
            project_id=self.active_project(active),
        )

    def delete_preference_event(
        self,
        session: SessionContext,
        event_id: str,
    ) -> bool:
        active = self._resolve_session(session)
        if active is None:
            raise PermissionError("Authenticate again before deleting PreferenceCore data")
        deleted = self.preference_store.delete(
            active.actor,
            owner_id=self.owner.user_id,
            event_id=event_id,
            project_id=self.active_project(active),
        )
        if deleted:
            self.audit.append(
                "preference_feedback_delete",
                actor_id=active.actor.user_id,
                session_id=active.session_id,
                outcome="complete",
                details={"event_id": event_id},
            )
        return deleted

    def _remember_preference_candidate(
        self,
        session: SessionContext,
        *,
        user_text: str,
        assistant_text: str,
        provider: str,
        offline: bool,
        confirmation_required: bool = False,
        tool_names: tuple[str, ...] = (),
    ) -> None:
        # Safety/confirmation copy is not a trainable style target. PreferenceCore
        # may change presentation style later, but it must never learn to weaken
        # required previews or local policy messages.
        if (
            not self.preference_learning_enabled
            or confirmation_required
            or provider in {"local-safety", "local-policy"}
        ):
            with self._preference_lock:
                self._preference_candidates.pop(session.session_id, None)
            return
        if contains_prohibited_secret(user_text) or contains_prohibited_secret(assistant_text):
            with self._preference_lock:
                self._preference_candidates.pop(session.session_id, None)
            return
        candidate = _PreferenceCandidate(
            user_text=redact_text(user_text).strip(),
            assistant_text=redact_text(assistant_text).strip(),
            provider=str(provider),
            offline=bool(offline),
            confirmation_required=False,
            tool_names=tuple(str(item) for item in tool_names),
            project_id=self.active_project(session),
        )
        if not candidate.user_text or not candidate.assistant_text:
            return
        with self._preference_lock:
            self._preference_candidates[session.session_id] = candidate

    def _record_preference_feedback(
        self,
        session: SessionContext,
        *,
        feedback_kind: str,
        preferred_text: str | None = None,
    ) -> PreferenceEvent:
        if session.actor.role is not Role.OWNER or session.actor.user_id != self.owner.user_id:
            raise PermissionError("PreferenceCore feedback belongs to the owner profile")
        with self._preference_lock:
            candidate = self._preference_candidates.get(session.session_id)
        if candidate is None:
            raise LookupError("There is no eligible previous ASHER response in this session to label")
        if candidate.project_id != self.active_project(session):
            raise LookupError('The feedback candidate belongs to a different project')
        event = self.preference_store.record(
            session.actor,
            owner_id=self.owner.user_id,
            session_id=session.session_id,
            user_text=candidate.user_text,
            assistant_text=candidate.assistant_text,
            feedback_kind=feedback_kind,
            project_id=candidate.project_id,
            preferred_text=preferred_text,
            context={
                "provider": candidate.provider,
                "offline": candidate.offline,
                "confirmation_required": candidate.confirmation_required,
                "tool_names": list(candidate.tool_names),
                "user_chars": len(candidate.user_text),
                "assistant_chars": len(candidate.assistant_text),
            },
        )
        with self._preference_lock:
            self._preference_candidates.pop(session.session_id, None)
        self.audit.append(
            "preference_feedback",
            actor_id=session.actor.user_id,
            session_id=session.session_id,
            outcome="recorded",
            details={
                "feedback_kind": event.feedback_kind,
                "dimensions": list(event.dimensions),
                "has_preferred_text": event.preferred_text is not None,
                "tool_count": len(candidate.tool_names),
            },
        )
        return event

    def _handle_preference_control(
        self,
        text: str,
        session: SessionContext,
    ) -> CompanionReply | None:
        lowered = text.casefold().strip()
        is_control = lowered in {
            "preference learning on",
            "preference learning off",
            "preference status",
        } or lowered.startswith("feedback ")
        if not is_control:
            return None
        if session.actor.role is not Role.OWNER or session.actor.user_id != self.owner.user_id:
            return CompanionReply(
                "PreferenceCore is available only to the owner profile.",
                offline=True,
                provider="preference-local",
            )
        if lowered == "preference learning on":
            self.configure_preference_learning(session, enabled=True)
            return CompanionReply(
                "Preference learning is on. I will only save responses you explicitly label, and the data stays local.",
                offline=True,
                provider="preference-local",
            )
        if lowered == "preference learning off":
            self.configure_preference_learning(session, enabled=False)
            return CompanionReply(
                "Preference learning is off. Existing local feedback stays stored until you delete it.",
                offline=True,
                provider="preference-local",
            )
        if lowered == "preference status":
            state = "on" if self.preference_store.enabled else "off"
            count = len(
                self.preference_store.list_events(
                    session.actor,
                    owner_id=self.owner.user_id,
                    limit=5000,
                    project_id=self.active_project(session),
                )
            )
            return CompanionReply(
                f"Preference learning is {state}. Saved feedback examples: {count}.",
                offline=True,
                provider="preference-local",
            )
        if not self.preference_store.enabled:
            return CompanionReply(
                "Preference learning is off. Say 'preference learning on' before saving feedback.",
                offline=True,
                provider="preference-local",
            )
        payload = text[len("feedback "):].strip()
        normalized = payload.casefold().strip()
        aliases = {
            "accept": "accept_response",
            "good": "accept_response",
            "reject": "reject_response",
            "bad": "reject_response",
            "shorter": "shorter",
            "too verbose": "shorter",
            "more detailed": "more_detailed",
            "more detail": "more_detailed",
            "more direct": "more_direct",
            "ask less": "ask_less",
            "ask more": "ask_more",
            "suggest more": "suggest_more",
            "suggest less": "suggest_less",
        }
        if normalized.startswith("preferred:"):
            preferred = payload.split(":", 1)[1].strip()
            event = self._record_preference_feedback(
                session,
                feedback_kind="preferred_reply",
                preferred_text=preferred,
            )
        else:
            kind = aliases.get(normalized)
            if kind is None:
                return CompanionReply(
                    "Use feedback accept, reject, shorter, more detailed, more direct, ask less, ask more, suggest more, suggest less, or 'feedback preferred: ...'.",
                    offline=True,
                    provider="preference-local",
                )
            event = self._record_preference_feedback(
                session,
                feedback_kind=kind,
            )
        dimensions = ", ".join(event.dimensions)
        return CompanionReply(
            f"Saved as local PreferenceCore feedback ({dimensions}).",
            offline=True,
            provider="preference-local",
        )

    @traced_request
    def handle_text(self, text: str, session: SessionContext, *, on_token=None,
                    source: str = "explicit text", source_confidence: float = 1.0) -> CompanionReply:
        check_request()
        if self.loop.active is not None and self.loop.active.token.cancelled:
            self.loop.cancel("Superseded by a new request")
        text = str(text).strip()
        if not text:
            return CompanionReply("Please tell me what you would like me to do.")
        if contains_prohibited_secret(text) or re.search(
            r"\b(?:password|passcode|pin|api[ _-]?key|api[ _-]?token|credential|credentials)\b",
            text.casefold(),
        ):
            return CompanionReply(
                "I do not store, reveal, or transmit passwords, PINs, API keys, tokens, or credentials.",
                offline=True,
                provider="local-safety",
            )
        lowered = text.casefold().rstrip(".,!?;:")
        if lowered in {"emergency stop", "stop everything", "asher emergency stop"}:
            self.goal_dialogue.pause(session.session_id)
            updates = tuple(self.loop.trigger_emergency_stop())
            return CompanionReply("Emergency stop activated. Any active plan was cancelled.", updates)
        if lowered in {"cancel", "stop", "never mind", "nevermind"}:
            self.goal_dialogue.pause(session.session_id)
            updates = tuple(self.loop.cancel())
            return CompanionReply("Cancelled.", updates)
        active_session = self._resolve_session(session)
        if active_session is None:
            self.loop.states.transition(
                AssistantState.LOCKED,
                "Authentication required",
                reason="session_invalid_or_expired",
            )
            return CompanionReply(
                "Your authenticated session has expired or is no longer valid. Please authenticate again.",
                offline=self.planner.offline,
                provider=self.planner.last_provider,
            )
        session = active_session
        selection = re.fullmatch(r'use project ([A-Za-z0-9_-]{1,64})', lowered)
        if selection or lowered == 'leave project':
            scope = self.select_project(session, selection[1] if selection else '')
            return CompanionReply('Memory context: ' + (scope or 'global') + '. Saved facts are not moved.', provider='local-policy')
        scope = self.active_project(session)
        preference_control = self._handle_preference_control(text, session)
        if preference_control is not None:
            return preference_control
        try:
            goal_turn = self.goal_dialogue.route(text, session, scope)
        except ValueError as error:
            return CompanionReply(str(error), provider='local-safety')
        if goal_turn is not None and goal_turn.control:
            if self.loop.active is None:
                return CompanionReply('No running tool task. Approved document drafts remain available for review or reconciliation.',
                                      provider='personal-operator', intent=goal_turn.intent)
            updates = tuple(self.pause_job(session) if goal_turn.control == 'pause' else self.loop.resume_paused(session))
            return CompanionReply(next((u.message for u in reversed(updates) if u.message), 'Task state updated.'),
                                  updates, provider='personal-operator', intent=goal_turn.intent)
        if goal_turn is not None and goal_turn.response:
            self.working_memory.append(session.session_id, 'user', text, project_id=scope)
            self.working_memory.append(session.session_id, 'assistant', goal_turn.response, project_id=scope)
            return CompanionReply(goal_turn.response, provider='personal-operator', intent=goal_turn.intent)
        context: dict[str, Any] = {"session": session, "request_id": current_request_id()}
        if goal_turn is not None and goal_turn.conversation_only:
            context['conversation_only'] = True
        source = source if source in {"speech", "explicit text", "inferred"} else "explicit text"
        source_confidence = max(0.0, min(1.0, float(source_confidence)))
        with self._context_lock:
            continuation = dict(self._session_context.get(session.session_id, {}))
        # Only send continuation context when the wording needs it. This keeps
        # unrelated contact/app names out of remote provider prompts.
        last_contact = continuation.get("last_contact", "")
        last_app = continuation.get("last_app", "")
        last_search_query = continuation.get("last_search_query", "")
        if last_contact and any(token in lowered for token in ("him", "her", "them", "same person", "that contact")):
            context["last_contact"] = last_contact
        if last_app and any(token in lowered for token in ("it", "that window", "same app", "close it")):
            context["last_app"] = last_app
        if last_search_query and any(token in lowered for token in ("that", "it", "the same", "same topic", "previous topic", "same thing", "previous search")):
            context["last_search_query"] = last_search_query
        # Recent dialogue is session scoped and stays with on-device providers.
        # It is not long-term memory and is not supplied to remote providers.
        context["local_conversation"] = [
            {"role": turn.role, "text": redact_text(turn.text)[:1600]}
            for turn in self.working_memory.recent(session.session_id, limit=8, project_id=scope)
        ]
        emotional = infer_emotional_context(text)
        if emotional is not None:
            context["emotional_guidance"] = emotional.response_guidance
        candidate_memories = []
        # Long-term values only enter a guaranteed local Ollama prompt. When a
        # cloud planner is enabled, memory is available only through explicit
        # local retrieval tools after normal policy checks.
        local_only = (self.planner.ollama is not None and self.planner.ollama.offline
                      and self.planner.policy.mode is ReasoningMode.OFFLINE_ONLY)
        if local_only and self.memory_store.enabled:
            candidate_memories = self.memory_retriever.retrieve(
                session.actor, owner_id=session.actor.user_id, query=text,
                include_sensitive=False, limit=3,
                project_id=scope,
            )
            if candidate_memories:
                context["local_memory"] = [
                    {"key": item.record.key, "value": redact_text(item.record.value)[:1200], "type": item.record.memory_type,
                     'source_type': item.record.source_type, 'project_id': item.record.project_id,
                     'review_status': ', '.join(item.record.annotations) or 'current', 'source': item.record.source}
                    for item in candidate_memories
                ]
        if session.actor.role is Role.OWNER:
            context['style_guidance'] = self.preference_store.style_hints(session.actor, owner_id=session.actor.user_id, project_id=scope)
        self.working_memory.append(session.session_id, "user", redact_text(text), project_id=scope)
        self.loop.states.transition(
            AssistantState.THINKING,
            "Understanding and planning the request",
            actor_id=session.actor.user_id,
        )
        plan = goal_turn.plan if goal_turn is not None and goal_turn.plan is not None else cancellable_call(
            lambda: self.planner.plan(text, context=context, on_token=on_token) if on_token is not None else self.planner.plan(text, context=context))
        check_request()
        if goal_turn is not None:
            if goal_turn.conversation_only and plan.steps:
                return CompanionReply('We are discussing the idea. Execution needs an explicit instruction and approved scope.',
                                      provider='personal-operator', intent=goal_turn.intent)
            plan = replace(plan, intent=goal_turn.intent)
        bound_steps = []
        for step in plan.steps:
            if step.call.tool_name.startswith('memory.'):
                arguments = dict(step.call.arguments)
                if arguments.get('project_id', scope) != scope:
                    return CompanionReply('Memory access outside the selected project was blocked.', provider='local-policy')
                arguments['project_id'] = scope
                step = replace(step, call=replace(step.call, arguments=arguments))
            bound_steps.append(step)
        plan = replace(plan, steps=tuple(bound_steps))
        if (
            not self.memory_store.enabled
            and any(step.call.tool_name.startswith("memory.") for step in plan.steps)
        ):
            self.audit.append(
                "memory_policy",
                actor_id=session.actor.user_id,
                session_id=session.session_id,
                outcome="disabled",
            )
            self.loop.states.transition(
                AssistantState.ERROR,
                "Long-term memory is disabled",
                reason="memory_disabled",
            )
            return CompanionReply(
                "Long-term memory is disabled in local privacy settings.",
                offline=True,
                provider="local-policy",
            )
        emotional = infer_emotional_context(text)
        if emotional is not None and plan.provider == "fallback" and not plan.steps and plan.response:
            response = {
                "frustrated": "That sounds frustrating. I can help break it into the next practical step.",
                "tired": "You sound tired, so I’ll keep this brief. What is the smallest useful next step?",
                "excited": "That sounds exciting. I’m ready to help with the next step.",
                "urgent": "I hear the urgency. I’ll start with the fastest safe option.",
            }.get(emotional.cue, plan.response)
            check_request()
            with self._requests.guard():
                self.working_memory.append(session.session_id, "assistant", redact_text(response), project_id=scope)
            self.loop.states.transition(
                AssistantState.SUCCESS,
                "Response ready",
                provider=plan.provider,
                offline=plan.offline,
            )
            self._remember_preference_candidate(
                session,
                user_text=text,
                assistant_text=response,
                provider=plan.provider,
                offline=plan.offline,
            )
            return CompanionReply(response, offline=plan.offline, provider=plan.provider, route=plan.route)
        if not plan.steps:
            response = plan.response or "I’m not sure how to help with that yet."
            self.goal_dialogue.reply_options(session.session_id, scope, response)
            check_request()
            with self._requests.guard():
                self.working_memory.append(session.session_id, "assistant", redact_text(response), project_id=scope)
            self.loop.states.transition(
                AssistantState.SUCCESS,
                "Response ready",
                provider=plan.provider,
                offline=plan.offline,
            )
            self._remember_preference_candidate(
                session,
                user_text=text,
                assistant_text=response,
                provider=plan.provider,
                offline=plan.offline,
            )
            return CompanionReply(response, offline=plan.offline, provider=plan.provider, route=plan.route, intent=plan.intent)
        updates = tuple(self.loop.start(as_execution_plan(plan, source=source, source_confidence=source_confidence), session, dry_run=self.config.dry_run))
        self._update_context(updates, session)
        confirmation_id = next((item.confirmation_id for item in updates if item.confirmation_id), None)
        text_reply = next((item.message for item in reversed(updates) if item.message), plan.response or "Working on it.")
        text_reply = self._operator_message(updates, text_reply)
        # Speak observed read results instead of replacing them with a generic
        # dispatch summary. Canonical verification outcomes remain unchanged.
        clock_result = next((item.result for item in updates if item.result is not None
                             and item.result.tool_name == 'system.local_time' and item.result.success), None)
        if len(plan.steps) == 1 and confirmation_id is None and clock_result is not None:
            text_reply = clock_result.message
        project_handoff = next((item.result for item in updates if item.result is not None
                                and item.result.tool_name == 'app.open_project'
                                and any(e.kind == 'project_handoff' for e in item.result.evidence)), None)
        if len(plan.steps) == 1 and confirmation_id is None and project_handoff is not None:
            text_reply = project_handoff.message
        referenced_memories = list(self._memory_reference(item.record) for item in candidate_memories) if plan.provider == "ollama" else []
        memory_step = next((step for step in plan.steps if step.call.tool_name == "memory.search"), None)
        if confirmation_id is None and memory_step is not None and session.actor.role in {Role.OWNER, Role.TRUSTED}:
            query = str(memory_step.call.arguments.get("query", ""))
            records = self.memory_retriever.retrieve(
                session.actor,
                owner_id=self.owner.user_id,
                query=query,
                include_sensitive=False,
                limit=3,
                project_id=scope,
            )
            if records:
                referenced_memories.extend(self._memory_reference(item.record) for item in records)
                text_reply = " ".join(
                    f"Saved{' (' + ', '.join(item.record.annotations) + ')' if item.record.annotations else ''} {item.record.key}: {redact_text(item.record.value)}."
                    for item in records
                )
            else:
                text_reply = "I do not have a non-sensitive memory matching that yet."
        check_request()
        with self._requests.guard():
            self.working_memory.append(session.session_id, "assistant", redact_text(text_reply), project_id=scope)
        self._remember_preference_candidate(
            session,
            user_text=text,
            assistant_text=text_reply,
            provider=plan.provider,
            offline=plan.offline,
            confirmation_required=confirmation_id is not None,
            tool_names=tuple(step.call.tool_name for step in plan.steps),
        )
        unique_refs = {item["memory_id"]: item for item in referenced_memories}
        return CompanionReply(text_reply, updates, offline=plan.offline, provider=plan.provider,
                              confirmation_id=confirmation_id, memory_refs=tuple(unique_refs.values()), route=plan.route, intent=plan.intent)

    @staticmethod
    def _operator_message(updates, default):
        results = [item.result for item in updates if item.result is not None]
        if results and all(result.tool_name.startswith('operator.') for result in results):
            if not any(result.outcome is ActionOutcome.WAITING_OWNER for result in results):
                return '\n'.join(dict.fromkeys(result.message for result in results))
        return default

    @staticmethod
    def _memory_reference(record):
        return {
            "memory_id": record.memory_id,
            "key": record.key,
            "source": record.source,
            "confidence": record.confidence,
            "timestamp": record.updated_at.isoformat(),
            'project_id': record.project_id, 'source_type': record.source_type,
            'source_id': record.source_id, 'annotations': list(record.annotations),
        }

    def stop_current_task(self, *, request_id: str | None = None):
        context = self._requests.cancel()
        identity = request_id or (context.request_id if context else "")
        updates = self.loop.cancel("Cancelled by user")
        self.audit.append("request_cancelled", outcome="cancelled",
                          request_id=identity,
                          details={"message": "Cancelled by user"})
        self.loop.states.transition(AssistantState.STANDBY, "Cancelled by user",
                                    request_id=identity)
        return updates

    @property
    def memory_enabled(self) -> bool:
        return self.memory_store.enabled

    @property
    def memory_retention_days(self) -> int:
        return self.memory_store.retention_days

    def configure_memory(self, *, enabled: bool, retention_days: int) -> None:
        """Persist the local long-term-memory policy shared by every tool."""

        self.memory_store.configure(
            enabled=enabled,
            retention_days=retention_days,
        )

    @traced_continuation
    def approve(self, confirmation_id: str, session: SessionContext, *, device_authenticated: bool = False) -> CompanionReply:
        active_session = self._resolve_session(session)
        if active_session is None:
            update = ExecutionUpdate(
                "denied",
                "Approval denied because the authenticated session is expired or invalid.",
            )
            return CompanionReply(
                update.message,
                (update,),
                offline=self.planner.offline,
                provider=self.planner.last_provider,
            )
        session = active_session
        pending = self.registry.confirmations.get(confirmation_id)
        if pending is None:
            update = ExecutionUpdate("denied", "That confirmation is missing or expired.")
            return CompanionReply(update.message, (update,), offline=self.planner.offline, provider=self.planner.last_provider)
        if pending.actor_id != session.actor.user_id or pending.session_id != session.session_id:
            update = ExecutionUpdate("denied", "That confirmation belongs to a different authenticated session.")
            return CompanionReply(update.message, (update,), offline=self.planner.offline, provider=self.planner.last_provider)
        if device_authenticated:
            auth = self.strong_authenticator.verify(
                f"Authorize ASHER action: {pending.tool_name} targeting {pending.target}"
            )
            if not auth.verified:
                self.audit.append(
                    "strong_auth_failed",
                    actor_id=session.actor.user_id,
                    session_id=session.session_id,
                    tool_name=pending.tool_name,
                    target=pending.target,
                    outcome="denied",
                )
                update = ExecutionUpdate("denied", "Device authentication was not verified; the action remains pending.")
                return CompanionReply(update.message, (update,), offline=self.planner.offline, provider=self.planner.last_provider)
        method = AuthMethod.DEVICE_CREDENTIAL if device_authenticated else AuthMethod.LOCAL_UI
        if self._resolve_session(session) is None:
            return CompanionReply('Session changed during device authentication; approval denied.',
                                  (ExecutionUpdate('denied', 'Fresh authorization required'),))
        updates = tuple(self.loop.approve_and_resume(confirmation_id, session, method))
        message = next((item.message for item in reversed(updates) if item.message), 'Approval processed.')
        return CompanionReply(self._operator_message(updates, message), updates, offline=self.planner.offline, provider=self.planner.last_provider)

    @traced_continuation
    def resume_paused(self, session: SessionContext) -> CompanionReply:
        active_session = self._resolve_session(session)
        if active_session is None:
            update = ExecutionUpdate(
                "denied",
                "Resume denied because the authenticated session is expired or invalid.",
            )
            return CompanionReply(update.message, (update,))
        updates = tuple(self.loop.resume_paused(active_session))
        return CompanionReply(next((item.message for item in reversed(updates) if item.message), "Plan resumed."), updates, offline=self.planner.offline, provider=self.planner.last_provider)

    def list_jobs(self, session: SessionContext):
        active = self._resolve_session(session)
        if active is None or active.actor.role is Role.GUEST:
            raise PermissionError('An authenticated job owner is required')
        return self.jobs.list_jobs(active.actor.user_id)

    def project_reports(self, session: SessionContext):
        active = self._resolve_session(session)
        if active is None or active.actor.role is Role.GUEST:
            raise PermissionError('Authenticate before viewing project reports')
        return self.registry.project_supervisor.store.reports(active.actor.user_id)

    def project_capabilities(self, session: SessionContext):
        active = self._resolve_session(session)
        if active is None or active.actor.role is Role.GUEST:
            raise PermissionError('Authenticate before probing project providers')
        return self.registry.project_supervisor.capabilities()

    def reconcile_project(self, run_id: str, session: SessionContext):
        active = self._resolve_session(session)
        if active is None or active.actor.role is Role.GUEST:
            raise PermissionError('Authenticate before reconciling project work')
        return self.registry.project_supervisor.reconcile_session(run_id, active.actor.user_id)

    def project_handoff(self, profile_id: str, goal: str, session: SessionContext):
        active = self._resolve_session(session)
        if active is None or active.actor.role is not Role.OWNER:
            raise PermissionError('Owner review is required for a coding-agent handoff')
        return self.registry.project_supervisor.manual_handoff(profile_id, goal)

    def recover_job(self, plan, session: SessionContext) -> CompanionReply:
        active = self._resolve_session(session)
        if active is None or active.actor.role is Role.GUEST:
            raise PermissionError('Authenticate again before recovering a task')
        try:
            identity = self.jobs.request_id(plan.plan_id, active.actor.user_id)
        except JobBlocked as error:
            return CompanionReply(str(error), (ExecutionUpdate('denied', str(error)),))
        # Reserve the same controller request path as a new request, retaining
        # the durable identity and propagating stop to the recovered worker.
        with request_scope(RequestContext(identity, CancellationToken())):
            context = self._requests.begin()
            try:
                updates = tuple(self.loop.recover(plan, active))
                check_request()
                return CompanionReply(updates[-1].message, updates, request_id=identity)
            finally:
                self._requests.finish(context)

    def pause_job(self, session: SessionContext):
        active = self._resolve_session(session)
        current = self.loop.active
        if active is None or current is None or current.session.session_id != active.session_id:
            raise PermissionError('Only the active task session may pause it')
        return self.loop.pause()

    def cancel_job(self, job_id: str, session: SessionContext):
        active = self._resolve_session(session)
        if active is None or active.actor.role is Role.GUEST:
            raise PermissionError('Authenticate again before cancelling a task')
        current = self.loop.active
        if current and current.plan.plan_id == job_id:
            if current.session.actor.user_id != active.actor.user_id:
                raise PermissionError('Task belongs to another actor')
            return self.loop.cancel()
        self.jobs.cancel_saved(job_id, active.actor.user_id)

    @traced_continuation
    def reject(self, confirmation_id: str, session: SessionContext) -> CompanionReply:
        active_session = self._resolve_session(session)
        if active_session is None:
            update = ExecutionUpdate(
                "denied",
                "Rejection denied because the authenticated session is expired or invalid.",
            )
            return CompanionReply(update.message, (update,))
        updates = tuple(self.loop.reject(confirmation_id, active_session))
        return CompanionReply("The action was rejected.", updates)

    def emergency_stop(self) -> CompanionReply:
        updates = tuple(self.loop.trigger_emergency_stop())
        return CompanionReply("Emergency stop activated.", updates)

    def reset_emergency_stop(self, *, local_ui_confirmed: bool) -> bool:
        return self._emergency_stop.reset(local_ui_confirmed=local_ui_confirmed)

    def _update_context(
        self,
        updates: tuple[ExecutionUpdate, ...],
        session: SessionContext,
    ) -> None:
        changed: dict[str, str] = {}
        for update in updates:
            if update.result is None:
                continue
            for evidence in update.result.evidence:
                if evidence.kind == "window_observed":
                    value = str(evidence.data.get("window_title", "")).strip()
                    if value:
                        changed["last_app"] = value
                if evidence.kind in {"chat_prepared", "dry_run_chat"}:
                    value = str(evidence.data.get("contact", "")).strip()
                    if value:
                        changed["last_contact"] = value
                query_val = str(evidence.data.get("query", "")).strip()
                if query_val:
                    changed["last_search_query"] = query_val
        if changed:
            with self._context_lock:
                self._session_context.setdefault(session.session_id, {}).update(changed)


def _load_contact_resolver() -> ContactResolver:
    try:
        from asher.voice.vocabulary import DynamicVocabulary
        from pathlib import Path

        project_root = Path(__file__).resolve().parents[2]
        vocabulary = DynamicVocabulary(
            contacts_path=project_root / "data" / "voice_contacts.json",
            applications_path=project_root / "data" / "apps.json",
        )
        contacts, aliases = vocabulary.contacts_and_aliases()
        return ContactResolver(tuple(contacts), aliases)
    except Exception:
        return ContactResolver()
