"""Shared types for authorization, planning, tools, and observable results."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum, IntEnum
from typing import Any
from uuid import uuid4


def utc_now() -> datetime:
    return datetime.now(UTC)


class Role(str, Enum):
    OWNER = "owner"
    TRUSTED = "trusted"
    GUEST = "guest"


class RiskLevel(IntEnum):
    CONVERSATION = 0
    HARMLESS_LOCAL = 1
    EXTERNAL_COMMUNICATION = 2
    SENSITIVE = 3
    FINANCIAL_OR_SECURITY = 4


class AuthMethod(str, Enum):
    SHARED_LOCAL = "shared_local"  # Explicit shared microphone mode; no identity claim.
    NONE = "none"
    VOICE = "voice"
    LOCAL_UI = "local_ui"
    DEVICE_CREDENTIAL = "device_credential"


class ActionOutcome(str, Enum):
    VERIFIED = "verified"
    DISPATCHED_UNVERIFIED = "dispatched_unverified"
    WAITING_OWNER = "waiting_owner"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"
    DRY_RUN = "dry_run"


class GoalIntent(str, Enum):
    IDEATE = 'ideate'
    PLAN = 'plan'
    EXECUTE = 'execute'
    REVIEW = 'review'
    PAUSED = 'paused'
    RESUME = 'resume'


class EvidenceGrade(str, Enum):
    CONFIRMED = "confirmed"
    PARTIAL = "partial"
    NOT_OBSERVED = "not_observed"
    CONTRADICTED = "contradicted"
    INACCESSIBLE = "inaccessible"


@dataclass(frozen=True)
class Actor:
    user_id: str
    display_name: str
    role: Role
    permissions: frozenset[str] = frozenset()


@dataclass(frozen=True)
class SessionContext:
    session_id: str
    actor: Actor
    authenticated_at: datetime
    expires_at: datetime
    auth_method: AuthMethod
    suspicious: bool = False


@dataclass(frozen=True)
class Confirmation:
    confirmation_id: str
    tool_name: str
    target: str
    effect: str
    preview: dict[str, Any]
    risk: RiskLevel
    expires_at: datetime
    session_id: str = ""
    actor_id: str = ""
    argument_digest: str = ""
    approved: bool = False
    method: AuthMethod = AuthMethod.NONE


@dataclass(frozen=True)
class ToolCall:
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = field(default_factory=lambda: uuid4().hex)
    confirmation: Confirmation | None = None


@dataclass(frozen=True)
class Evidence:
    kind: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    observed_at: datetime = field(default_factory=utc_now)
    source: str = ""
    evidence_id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(frozen=True)
class VerificationResult:
    grade: EvidenceGrade = EvidenceGrade.NOT_OBSERVED
    expected_postcondition: str = ""
    method: str = ""
    evidence: tuple[Evidence, ...] = ()
    summary: str = "No independent postcondition observation is available."
    request_id: str = ""
    step_id: str = ""
    call_id: str = ""

    def __post_init__(self) -> None:
        if self.grade is EvidenceGrade.CONFIRMED and not (
            self.expected_postcondition.strip() and self.method.strip()
            and self.evidence and all(item.source.strip() for item in self.evidence)
        ):
            raise ValueError("Confirmed verification requires a postcondition, method and sourced evidence")


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    tool_name: str
    success: bool
    status: str
    message: str
    evidence: tuple[Evidence, ...] = ()
    error_code: str | None = None
    retryable: bool = False
    dry_run: bool = False
    started_at: datetime = field(default_factory=utc_now)
    completed_at: datetime = field(default_factory=utc_now)
    request_id: str = ""
    verification: VerificationResult | None = None
    step_id: str = ""
    attempt: int = 1

    @property
    def outcome(self) -> ActionOutcome:
        if self.status == "cancelled" or self.error_code == "cancelled":
            return ActionOutcome.CANCELLED
        if self.status in {"awaiting_confirmation", "awaiting_strong_auth"}:
            return ActionOutcome.WAITING_OWNER
        if self.status == "paused":
            return ActionOutcome.PAUSED
        if not self.success:
            return ActionOutcome.FAILED
        if self.dry_run:
            return ActionOutcome.DRY_RUN
        if self.verification and self.verification.grade is EvidenceGrade.CONFIRMED:
            return ActionOutcome.VERIFIED
        return ActionOutcome.DISPATCHED_UNVERIFIED

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        for key in ("started_at", "completed_at"):
            value[key] = value[key].isoformat()
        for item in value["evidence"]:
            item["observed_at"] = item["observed_at"].isoformat()
        if value["verification"] is not None:
            for item in value["verification"]["evidence"]:
                item["observed_at"] = item["observed_at"].isoformat()
        value["outcome"] = self.outcome.value
        return value


@dataclass(frozen=True)
class PlanStep:
    call: ToolCall
    description: str
    depends_on: tuple[str, ...] = ()
    step_id: str = field(default_factory=lambda: uuid4().hex)
    expected_postcondition: str = ""
    verification_method: str = ""


@dataclass(frozen=True)
class ExecutionPlan:
    goal: str
    steps: tuple[PlanStep, ...]
    plan_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: datetime = field(default_factory=utc_now)
    request_id: str = ""
    source: str = "explicit text"
    source_confidence: float = 1.0
    intent: GoalIntent = GoalIntent.EXECUTE


@dataclass(frozen=True)
class TaskRequest:
    """Execution snapshot bound by the controller; this grants no permissions."""

    request_id: str
    principal: Actor
    session_id: str
    goal: str
    source: str
    scope: tuple[str, ...]
    cancellation_id: str
    dry_run: bool
    created_at: datetime = field(default_factory=utc_now)
    intent: GoalIntent = GoalIntent.EXECUTE
