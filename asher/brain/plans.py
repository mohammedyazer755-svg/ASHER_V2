"""Strict, provider-neutral plan schema."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import copy
from typing import Any

from asher.tools.registry import SchemaValidationError, ToolRegistry, validate_arguments
from asher.core.redaction import redact_text
from asher.types import ExecutionPlan, PlanStep, ToolCall, GoalIntent


@dataclass(frozen=True)
class ContactClarification:
    goal: str
    candidates: tuple[str, ...]
    tool: str
    message: str = ''
    recipient: str = ''


@dataclass(frozen=True)
class ProposedPlan:
    goal: str
    steps: tuple[PlanStep, ...] = ()
    response: str = ""
    provider: str = "deterministic"
    offline: bool = True
    route: Any = None
    intent: GoalIntent = GoalIntent.EXECUTE
    clarification: ContactClarification | None = None


class PlanValidationError(ValueError):
    pass


def validate_plan_payload(payload: dict[str, Any], registry: ToolRegistry, *, provider: str, offline: bool, allowed_tools=None) -> ProposedPlan:
    if not isinstance(payload, dict):
        raise PlanValidationError("Plan must be an object")
    if set(payload) != {'goal', 'response', 'steps'} or not isinstance(payload['goal'], str) or not isinstance(payload['response'], str):
        raise PlanValidationError('Plan fields must match the strict schema')
    if len(payload['goal']) > 8000 or len(payload['response']) > 32768:
        raise PlanValidationError('Plan text budget exceeded')
    goal = redact_text(payload['goal'].strip())
    response = redact_text(payload['response'].strip())
    raw_steps = payload['steps']
    if not isinstance(raw_steps, list) or len(raw_steps) > 8:
        raise PlanValidationError("A plan must contain between zero and eight steps")
    steps: list[PlanStep] = []
    known_step_ids: set[str] = set()
    for index, raw in enumerate(raw_steps):
        if not isinstance(raw, dict):
            raise PlanValidationError(f"Step {index + 1} is not an object")
        if set(raw) != {'id', 'tool', 'arguments', 'description', 'depends_on'} or not isinstance(raw['description'], str):
            raise PlanValidationError('Step fields must match the strict schema')
        name = raw.get("tool")
        arguments = raw.get("arguments", {})
        if not isinstance(name, str) or not name.strip():
            raise PlanValidationError(f"Step {index + 1} has no tool")
        if not isinstance(arguments, dict):
            raise PlanValidationError(f"Step {index + 1} arguments must be an object")
        step_id = raw.get("id")
        if not isinstance(step_id, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", step_id):
            raise PlanValidationError(f"Step {index + 1} has an invalid id")
        if step_id in known_step_ids:
            raise PlanValidationError(f"Duplicate step id: {step_id}")
        definition = registry.get(name.strip())
        if definition is None:
            raise PlanValidationError(f"Unknown tool: {name}")
        if allowed_tools is not None and name.strip() not in allowed_tools:
            raise PlanValidationError('Provider proposed an unauthorized tool')
        try:
            validate_arguments(definition.input_schema, arguments)
        except SchemaValidationError as error:
            raise PlanValidationError(f"Invalid arguments for {name}: {error}") from error
        dependencies = raw.get("depends_on", [])
        if not isinstance(dependencies, list) or not all(isinstance(item, str) for item in dependencies):
            raise PlanValidationError(f"Invalid dependencies for {name}")
        unknown_dependencies = set(dependencies) - known_step_ids
        if unknown_dependencies:
            raise PlanValidationError(
                f"Step {step_id} depends on unknown or future steps: "
                f"{', '.join(sorted(unknown_dependencies))}"
            )
        description = redact_text(str(raw.get("description", name)).strip())
        steps.append(
            PlanStep(
                ToolCall(name.strip(), arguments),
                description,
                tuple(dependencies),
                step_id,
            )
        )
        known_step_ids.add(step_id)
    return ProposedPlan(goal=goal, steps=tuple(steps), response=response, provider=provider, offline=offline)


def as_execution_plan(plan: ProposedPlan, *, source: str = "explicit text", source_confidence: float = 1.0) -> ExecutionPlan:
    return ExecutionPlan(goal=plan.goal, steps=plan.steps, source=source, source_confidence=source_confidence, intent=plan.intent)


PLAN_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "goal": {"type": "string"},
        "response": {"type": "string"},
        "steps": {
            "type": "array",
            "maxItems": 8,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "pattern": "^[A-Za-z][A-Za-z0-9_-]{0,63}$"},
                    "tool": {"type": "string"},
                    "arguments": {"type": "object"},
                    "description": {"type": "string"},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id", "tool", "arguments", "description", "depends_on"],
            },
        },
    },
    "required": ["goal", "response", "steps"],
}


def schema_for_tools(tool_schemas):
    """Close argument objects per session tool instead of a free-form object.

    Optional arguments remain optional in local validation. The structured-output
    contract supports the subset with all object fields required; other tools
    stay available via deterministic handlers and their normal policy path.
    """
    schema = copy.deepcopy(PLAN_JSON_SCHEMA)
    template = schema['properties']['steps']['items']
    variants = []
    selected = []
    def closed(value):
        if not isinstance(value, dict):
            return False
        if value.get('type') == 'object':
            props = value.get('properties', {})
            if set(value.get('required', [])) != set(props) or value.get('additionalProperties') is not False:
                return False
            return all(closed(child) for child in props.values())
        if value.get('type') == 'array':
            return closed(value.get('items', {}))
        return value.get('type') in {'string', 'number', 'integer', 'boolean'}
    for tool in tool_schemas:
        parameters = tool.get('parameters', {})
        if not closed(parameters):
            continue
        variant = copy.deepcopy(template)
        variant['properties']['tool'] = {'type': 'string', 'enum': [tool['name']]}
        variant['properties']['arguments'] = copy.deepcopy(parameters)
        variants.append(variant)
        selected.append(tool)
    if variants:
        schema['properties']['steps']['items'] = {'anyOf': variants}
    else:
        # All-conversation contract: empty plan only, still a closed item shape.
        template['properties']['arguments'] = {'type': 'object', 'properties': {}, 'required': [], 'additionalProperties': False}
        schema['properties']['steps']['maxItems'] = 0
    return schema, selected
