"""Fixed, local multi-step routines routed through the normal tool policy gate."""
from __future__ import annotations

import re
from dataclasses import dataclass

from asher.brain.plans import ProposedPlan
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.types import Evidence, PlanStep, RiskLevel, ToolCall


@dataclass(frozen=True)
class LocalRoutine:
    name: str
    title: str
    description: str
    steps: tuple[tuple[str, dict, str], ...]


CODING_SESSION = LocalRoutine(
    name="coding_session",
    title="Coding session",
    description="Open Visual Studio Code, open the local development dashboard, set master volume to 30%, and retrieve relevant project memory.",
    steps=(
        ("app.open", {"app_name": "code"}, "Open Visual Studio Code"),
        ("browser.navigate", {"url": "http://localhost:3000"}, "Open the local development dashboard"),
        ("system.set_volume", {"percent": 30}, "Set Windows master volume to 30%"),
        ("memory.search", {"query": "project"}, "Retrieve relevant project memory"),
    ),
)

ROUTINES = {CODING_SESSION.name: CODING_SESSION}


class RoutineApprovalTool:
    """No-op approval checkpoint; subsequent fixed steps still use each tool's policy."""

    def definitions(self) -> tuple[ToolDefinition, ...]:
        return (ToolDefinition(
            name="routine.approve",
            description="Require explicit local owner approval before starting a named built-in routine.",
            input_schema={"type": "object", "properties": {"routine": {"type": "string", "enum": list(ROUTINES)}}, "required": ["routine"], "additionalProperties": False},
            policy=ToolPolicy("local_routine", RiskLevel.SENSITIVE),
            timeout_seconds=3,
            handler=self.approve,
            preview=self.preview,
        ),)

    @staticmethod
    def preview(arguments):
        routine = ROUTINES[arguments["routine"]]
        summary = "\n".join(f"{index}. {label}" for index, (_tool, _args, label) in enumerate(routine.steps, 1))
        return routine.title, f"Approve the complete local routine:\n{summary}", {"routine": routine.name, "steps": summary}

    @staticmethod
    def approve(arguments, context: ToolContext):
        routine = ROUTINES[arguments["routine"]]
        context.cancellation.raise_if_cancelled()
        return successful_result(context.metadata["call_id"], context.metadata["tool_name"],
                                 f"Approved routine: {routine.title}.",
                                 (Evidence("routine_approved", "The user approved this fixed local routine", {"routine": routine.name}),),
                                 dry_run=context.dry_run)


def plan_local_routine(command: str, *, available_tools: set[str]) -> ProposedPlan | None:
    normalized = re.sub(r"[^a-z0-9 ]+", " ", command.casefold()).split()
    phrase = " ".join(normalized)
    routine = ROUTINES["coding_session"]
    if phrase not in {"start my coding session", "start coding session", "begin my coding session"}:
        return None
    if "routine.approve" not in available_tools:
        return None
    steps = [PlanStep(ToolCall("routine.approve", {"routine": routine.name}), "Request approval for the full coding session routine", step_id="approve_routine")]
    previous = "approve_routine"
    for index, (tool_name, arguments, description) in enumerate(routine.steps, 1):
        if tool_name not in available_tools:
            return None
        step_id = f"routine_step_{index}"
        steps.append(PlanStep(ToolCall(tool_name, dict(arguments)), description, (previous,), step_id))
        previous = step_id
    return ProposedPlan(goal=routine.title, steps=tuple(steps), response=f"Starting your {routine.title.casefold()} after approval.", provider="local-routine", offline=True)
