"""Cancellable, resumable plan execution with confirmation checkpoints."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

from asher.core.cancellation import CancelledError, CancellationToken, EmergencyStop
from asher.core.requests import current_request, current_request_id, RequestContext, request_scope
from asher.core.state import AssistantState, StateStore
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.tools.registry import ToolContext, ToolRegistry
from asher.types import ActionOutcome, AuthMethod, ExecutionPlan, SessionContext, TaskRequest, ToolCall, ToolResult


@dataclass(frozen=True)
class ExecutionUpdate:
    status: str
    message: str
    plan_id: str | None = None
    current_step: int = 0
    total_steps: int = 0
    result: ToolResult | None = None
    confirmation_id: str | None = None
    request_id: str = field(default_factory=current_request_id)
    outcome: ActionOutcome | None = None
    step_id: str = ""
    attempt: int = 0

    def __post_init__(self) -> None:
        if self.outcome is None:
            outcome = self.result.outcome if self.result else {
                "awaiting_confirmation": ActionOutcome.WAITING_OWNER,
                "awaiting_strong_auth": ActionOutcome.WAITING_OWNER,
                "cancelled": ActionOutcome.CANCELLED,
                "emergency_stopped": ActionOutcome.CANCELLED,
                "paused": ActionOutcome.PAUSED,
                "busy": ActionOutcome.PAUSED,
                "retrying": ActionOutcome.PAUSED,
                "complete": ActionOutcome.DISPATCHED_UNVERIFIED,
            }.get(self.status, ActionOutcome.FAILED)
            object.__setattr__(self, "outcome", outcome)
        if self.result:
            object.__setattr__(self, "step_id", self.result.step_id)
            object.__setattr__(self, "attempt", self.result.attempt)


@dataclass
class ActiveExecution:
    plan: ExecutionPlan
    session: SessionContext
    token: CancellationToken
    dry_run: bool
    request: TaskRequest | None = None
    next_index: int = 0
    results: list[ToolResult] = field(default_factory=list)
    attempts: dict[int, int] = field(default_factory=dict)
    waiting_confirmation_id: str | None = None
    paused: bool = False
    unlink_request: Any = field(default=lambda: None, repr=False)


class AgentLoop:
    def __init__(
        self,
        registry: ToolRegistry,
        confirmations: ConfirmationStore,
        audit: AuditLog,
        *,
        emergency_stop: EmergencyStop | None = None,
        states: StateStore | None = None,
        max_retries: int = 1,
    ) -> None:
        self.registry = registry
        self.confirmations = confirmations
        self.audit = audit
        self.emergency_stop = emergency_stop or EmergencyStop()
        self.states = states or StateStore()
        self.max_retries = max(0, max_retries)
        self._lock = threading.RLock()
        self._active: ActiveExecution | None = None

    @property
    def active(self) -> ActiveExecution | None:
        with self._lock:
            return self._active

    def start(self, plan: ExecutionPlan, session: SessionContext, *, dry_run: bool = True) -> list[ExecutionUpdate]:
        if not plan.steps:
            return [ExecutionUpdate("complete", "No tools were needed.", plan.plan_id)]
        with self._lock:
            if self._active is not None:
                return [ExecutionUpdate("busy", "Another plan is already running.", plan.plan_id)]
            token = CancellationToken()
            root = current_request()
            unlink = root.cancellation.add_callback(token.cancel) if root else lambda: None
            plan = replace(plan, request_id=root.request_id if root else plan.request_id or str(uuid4()))
            steps = []
            for step in plan.steps:
                definition = self.registry.get(step.call.tool_name)
                steps.append(replace(step,
                    expected_postcondition=step.expected_postcondition or (definition.expected_postcondition if definition else ""),
                    verification_method=step.verification_method or (definition.verification_method if definition else "")))
            plan = replace(plan, steps=tuple(steps))
            request = TaskRequest(plan.request_id, session.actor, session.session_id, plan.goal,
                                  plan.source, tuple(step.call.tool_name for step in plan.steps),
                                  plan.request_id, dry_run)
            self.emergency_stop.register(token)
            self._active = ActiveExecution(plan=plan, session=session, token=token, dry_run=dry_run,
                                           request=request, unlink_request=unlink)
            active = self._active
        self.audit.append("plan_started", request_id=plan.request_id, actor_id=session.actor.user_id, session_id=session.session_id, details={"plan_id": plan.plan_id, "steps": len(plan.steps)})
        self.states.transition(AssistantState.EXECUTING, "Executing the approved plan", plan_id=plan.plan_id, request_id=plan.request_id)
        return self._run_until_pause(active)

    def _run_until_pause(self, active: ActiveExecution) -> list[ExecutionUpdate]:
        if self.active is not active:
            return []
        with request_scope(RequestContext(active.plan.request_id or active.plan.plan_id, active.token)):
            return self._run_active(active)

    def _run_active(self, expected: ActiveExecution) -> list[ExecutionUpdate]:
        updates: list[ExecutionUpdate] = []
        while True:
            with self._lock:
                active = self._active
                if active is not expected:
                    return updates
                if active.token.cancelled:
                    updates.append(self._finish_cancelled(active))
                    return updates
                if active.paused or active.waiting_confirmation_id:
                    return updates
                if active.next_index >= len(active.plan.steps):
                    updates.append(self._finish_success(active))
                    return updates
                index = active.next_index
                step = active.plan.steps[index]

            if step.depends_on:
                completed_ids = {
                    item.step_id
                    for item in active.plan.steps[: active.next_index]
                }
                if not set(step.depends_on).issubset(completed_ids):
                    updates.append(
                        self._finish_failure(
                            active,
                            "A plan dependency was not completed.",
                        )
                    )
                    return updates
                outcomes = {result.step_id: result.outcome for result in active.results}
                if any(outcomes.get(identity) not in {ActionOutcome.VERIFIED, ActionOutcome.DRY_RUN}
                       for identity in step.depends_on):
                    updates.append(self._pause(active, "A dependency is unverified; reconcile it before continuing."))
                    return updates

            attempt = active.attempts.get(index, 0)
            active.attempts[index] = attempt + 1
            context = ToolContext(
                session=active.session,
                cancellation=active.token,
                dry_run=active.dry_run,
                metadata={"plan_id": active.plan.plan_id, "step_index": index,
                          "step_id": step.step_id, "attempt": attempt + 1,
                          "expected_postcondition": step.expected_postcondition,
                          "verification_method": step.verification_method,
                          "source": active.plan.source, "source_confidence": active.plan.source_confidence},
                request_id=active.plan.request_id,
            )
            try:
                self.states.transition(
                    AssistantState.EXECUTING,
                    step.description or f"Executing {step.call.tool_name}",
                    plan_id=active.plan.plan_id,
                    step_id=step.step_id,
                    step_index=index,
                    request_id=active.plan.request_id,
                )
                result = self.registry.execute(step.call, context)
            except CancelledError as error:
                updates.append(self._finish_cancelled(active, str(error)))
                return updates
            if active.token.cancelled or self.emergency_stop.latched:
                updates.append(self._finish_cancelled(active, active.token.reason or "Emergency stop activated"))
                return updates
            with self._lock:
                if self._active is not active or active.token.cancelled:
                    return updates
                result = replace(result, request_id=active.plan.request_id, step_id=step.step_id, attempt=attempt + 1)
                active.results.append(result)
            self.states.transition(
                AssistantState.OBSERVING,
                "Checking the tool result",
                plan_id=active.plan.plan_id,
                step_id=step.step_id,
                step_index=index,
                success=result.success,
                evidence_count=len(result.evidence),
                request_id=active.plan.request_id,
            )
            updates.append(ExecutionUpdate("step", result.message, active.plan.plan_id, index + 1, len(active.plan.steps), result))

            if result.status in {"awaiting_confirmation", "awaiting_strong_auth"}:
                active.attempts[index] = attempt  # A preview is not a dispatch attempt.
                confirmation_id = _confirmation_id(result)
                active.waiting_confirmation_id = confirmation_id
                self.states.transition(AssistantState.AWAITING_CONFIRMATION, result.message, confirmation_id=confirmation_id,
                                       plan_id=active.plan.plan_id, request_id=active.plan.request_id)
                updates.append(ExecutionUpdate(result.status, result.message, active.plan.plan_id, index + 1, len(active.plan.steps), result, confirmation_id))
                return updates

            if result.outcome is ActionOutcome.PAUSED:
                updates.append(self._pause(active, result.message))
                return updates
            if result.outcome is ActionOutcome.CANCELLED:
                updates.append(self._finish_cancelled(active, result.message))
                return updates

            if not result.success:
                definition = self.registry.get(step.call.tool_name)
                if result.retryable and definition is not None and definition.idempotent and attempt < self.max_retries:
                    updates.append(ExecutionUpdate("retrying", "The step failed transiently; retrying safely.", active.plan.plan_id, index + 1, len(active.plan.steps), result))
                    self.states.transition(
                        AssistantState.EXECUTING,
                        "Retrying the failed step safely",
                        plan_id=active.plan.plan_id,
                        step_id=step.step_id,
                        step_index=index,
                        request_id=active.plan.request_id,
                    )
                    continue
                updates.append(self._finish_failure(active, result.message))
                return updates
            active.next_index += 1

    def approve_and_resume(
        self,
        confirmation_id: str,
        session: SessionContext,
        method: AuthMethod,
    ) -> list[ExecutionUpdate]:
        with self._lock:
            active = self._active
            if active is None:
                return [ExecutionUpdate("error", "There is no active plan to approve.")]
            if active.waiting_confirmation_id != confirmation_id:
                return [ExecutionUpdate("error", "That confirmation does not belong to the active plan.", active.plan.plan_id, request_id=active.plan.request_id)]
            if (
                active.session.session_id != session.session_id
                or active.session.actor.user_id != session.actor.user_id
            ):
                return [
                    ExecutionUpdate(
                        "denied",
                        "That confirmation belongs to a different authenticated session.",
                        active.plan.plan_id,
                        request_id=active.plan.request_id,
                    )
                ]
            index = active.next_index
            step = active.plan.steps[index]
        try:
            approval = self.confirmations.approve(confirmation_id, session, method)
        except (ValueError, PermissionError) as error:
            return [ExecutionUpdate("denied", str(error), active.plan.plan_id, request_id=active.plan.request_id)]
        with self._lock:
            # Clear the checkpoint only after the actor/session-bound approval
            # was accepted. A failed/expired approval must remain resumable or
            # rejectable rather than leaving an orphaned active plan.
            if self._active is not active or active.waiting_confirmation_id != confirmation_id:
                return [ExecutionUpdate("error", "The active confirmation changed; no action was taken.", active.plan.plan_id, request_id=active.plan.request_id)]
            active.waiting_confirmation_id = None
            approved_call = replace(step.call, arguments=dict(step.call.arguments), confirmation=approval)
            active.plan = replace(active.plan, steps=active.plan.steps[:index]
                                  + (replace(step, call=approved_call),) + active.plan.steps[index + 1:])
        self.states.transition(
            AssistantState.EXECUTING,
            "Confirmation approved; resuming the plan",
            plan_id=active.plan.plan_id,
            request_id=active.plan.request_id,
        )
        return self._run_until_pause(active)

    def resume_paused(self, session: SessionContext) -> list[ExecutionUpdate]:
        with self._lock:
            active = self._active
            if active is None:
                return [ExecutionUpdate("error", "There is no active plan to resume.")]
            if not active.paused:
                return [ExecutionUpdate("error", "The active plan is not paused.", active.plan.plan_id, request_id=active.plan.request_id)]
            if (
                active.session.session_id != session.session_id
                or active.session.actor.user_id != session.actor.user_id
            ):
                return [
                    ExecutionUpdate(
                        "denied",
                        "That plan belongs to a different authenticated session.",
                        active.plan.plan_id,
                        request_id=active.plan.request_id,
                    )
                ]
            active.paused = False
        self.states.transition(
            AssistantState.EXECUTING,
            "Resuming paused plan",
            plan_id=active.plan.plan_id,
            request_id=active.plan.request_id,
        )
        self.audit.append(
            "plan_resumed",
            request_id=active.plan.request_id,
            actor_id=session.actor.user_id,
            session_id=session.session_id,
            outcome="resumed",
            details={"plan_id": active.plan.plan_id},
        )
        return self._run_until_pause(active)

    def reject(self, confirmation_id: str, session: SessionContext) -> list[ExecutionUpdate]:
        with self._lock:
            active = self._active
        if active is None:
            return [ExecutionUpdate("error", "There is no active plan to reject.")]
        if active.waiting_confirmation_id != confirmation_id:
            return [ExecutionUpdate("denied", "That confirmation does not belong to the active plan.",
                                    active.plan.plan_id, request_id=active.plan.request_id)]
        if (
            active.session.session_id != session.session_id
            or active.session.actor.user_id != session.actor.user_id
        ):
            return [
                ExecutionUpdate(
                    "denied",
                    "That confirmation belongs to a different authenticated session.",
                    active.plan.plan_id,
                    request_id=active.plan.request_id,
                )
            ]
        try:
            self.confirmations.reject(confirmation_id, session)
        except (ValueError, PermissionError) as error:
            return [ExecutionUpdate("denied", str(error), active.plan.plan_id, request_id=active.plan.request_id)]
        return [self._finish_failure(active, "The requested action was rejected.")]

    def cancel(self, reason: str = "Plan cancelled by user") -> list[ExecutionUpdate]:
        with self._lock:
            active = self._active
        if active is None:
            self.confirmations.cancel_all()
            return [ExecutionUpdate("cancelled", "No active plan remained.")]
        active.token.cancel(reason)
        self.confirmations.cancel_all()
        return [self._finish_cancelled(active, reason)]

    def trigger_emergency_stop(self) -> list[ExecutionUpdate]:
        self.emergency_stop.trigger()
        self.confirmations.cancel_all()
        with self._lock:
            active = self._active
        if active is None:
            self.states.transition(AssistantState.STOPPED, "Emergency stop activated")
            return [ExecutionUpdate("emergency_stopped", "Emergency stop activated.")]
        return [self._finish_cancelled(active, "Emergency stop activated")]

    def _finish_success(self, active: ActiveExecution) -> ExecutionUpdate:
        if not self._clear_active(active):
            return ExecutionUpdate("cancelled", "Cancelled by user", active.plan.plan_id, request_id=active.plan.request_id)
        results = {result.step_id: result for result in active.results}
        outcomes = {result.outcome for result in results.values()}
        outcome = (ActionOutcome.DRY_RUN if active.dry_run else ActionOutcome.VERIFIED
                   if outcomes == {ActionOutcome.VERIFIED} else ActionOutcome.DISPATCHED_UNVERIFIED)
        message = {
            ActionOutcome.DRY_RUN: "Dry-run plan completed. Live effects were not performed or verified.",
            ActionOutcome.VERIFIED: "Plan completed with verified postconditions.",
            ActionOutcome.DISPATCHED_UNVERIFIED: "Steps were dispatched, but some requested postconditions remain unverified.",
        }[outcome]
        self.states.transition(AssistantState.DISPATCHED_UNVERIFIED if outcome is ActionOutcome.DISPATCHED_UNVERIFIED else AssistantState.SUCCESS,
                               message, plan_id=active.plan.plan_id, outcome=outcome.value, request_id=active.plan.request_id)
        self.audit.append("plan_completed", request_id=active.plan.request_id, actor_id=active.session.actor.user_id, session_id=active.session.session_id,
                          outcome=outcome.value, details={"plan_id": active.plan.plan_id})
        return ExecutionUpdate("complete", message, active.plan.plan_id, len(active.plan.steps), len(active.plan.steps),
                               request_id=active.plan.request_id, outcome=outcome)

    def _pause(self, active: ActiveExecution, message: str) -> ExecutionUpdate:
        with self._lock:
            if self._active is not active or active.token.cancelled:
                return ExecutionUpdate("cancelled", "Cancelled by user", active.plan.plan_id, request_id=active.plan.request_id)
            active.paused = True
        self.states.transition(AssistantState.PAUSED, message, plan_id=active.plan.plan_id, outcome=ActionOutcome.PAUSED.value,
                               request_id=active.plan.request_id)
        self.audit.append("plan_paused", request_id=active.plan.request_id, actor_id=active.session.actor.user_id,
                          session_id=active.session.session_id, outcome="paused", details={"plan_id": active.plan.plan_id})
        return ExecutionUpdate("paused", message, active.plan.plan_id, active.next_index + 1, len(active.plan.steps),
                               request_id=active.plan.request_id, step_id=active.plan.steps[active.next_index].step_id)

    def _finish_failure(self, active: ActiveExecution, message: str) -> ExecutionUpdate:
        if not self._clear_active(active):
            return ExecutionUpdate("cancelled", "Cancelled by user", active.plan.plan_id, request_id=active.plan.request_id)
        self.states.transition(AssistantState.ERROR, message, plan_id=active.plan.plan_id, request_id=active.plan.request_id)
        # The user-facing message can contain a contact name, path, or provider
        # detail.  Keep that text in the in-memory/UI state, but record only a
        # stable status in the durable audit stream.
        self.audit.append(
            "plan_failed",
            request_id=active.plan.request_id,
            actor_id=active.session.actor.user_id,
            session_id=active.session.session_id,
            outcome="failed",
            details={"plan_id": active.plan.plan_id},
        )
        return ExecutionUpdate("failed", message, active.plan.plan_id, active.next_index + 1, len(active.plan.steps), request_id=active.plan.request_id)

    def _finish_cancelled(self, active: ActiveExecution, reason: str = "Plan cancelled") -> ExecutionUpdate:
        if not self._clear_active(active):
            return ExecutionUpdate("cancelled", "Cancelled by user", active.plan.plan_id, request_id=active.plan.request_id)
        self.states.transition(AssistantState.STOPPED, reason, plan_id=active.plan.plan_id, request_id=active.plan.request_id)
        self.audit.append(
            "plan_cancelled",
            request_id=active.plan.request_id,
            actor_id=active.session.actor.user_id,
            session_id=active.session.session_id,
            outcome="cancelled",
            details={"plan_id": active.plan.plan_id},
        )
        return ExecutionUpdate("cancelled", reason, active.plan.plan_id, active.next_index, len(active.plan.steps), request_id=active.plan.request_id)

    def _clear_active(self, active: ActiveExecution) -> bool:
        with self._lock:
            if self._active is active:
                self._active = None
                self.emergency_stop.unregister(active.token)
                active.unlink_request()
                return True
            return False


def _confirmation_id(result: ToolResult) -> str | None:
    for evidence in result.evidence:
        if evidence.kind == "confirmation_preview":
            return str(evidence.data.get("confirmation_id", "")) or None
    return None
