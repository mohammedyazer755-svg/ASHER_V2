"""ASHER companion state presentation and UI wiring."""
from __future__ import annotations
from asher.core.state import AssistantState


_COMPANION_ACTIVE_STATES = frozenset({
    AssistantState.WAKE_DETECTED,
    AssistantState.AUTHENTICATING,
    AssistantState.AUTHENTICATED,
    AssistantState.LOCKED,
    AssistantState.LISTENING,
    AssistantState.TRANSCRIBING,
    AssistantState.THINKING,
    AssistantState.AWAITING_CONFIRMATION,
    AssistantState.EXECUTING,
    AssistantState.OBSERVING,
    AssistantState.SPEAKING,
    AssistantState.SUCCESS,
    AssistantState.ERROR,
})

def should_use_companion_mode(state: AssistantState, microphone_active: bool) -> bool:
    """Return True only for an active voice interaction.

    Text-only planning never forces the immersive scene. The companion scene is
    a presentation mode layered on top of the same controller and safety policy.
    """

    return bool(microphone_active and state in _COMPANION_ACTIVE_STATES)


def orb_phase(state: AssistantState) -> str:
    """Canonical presentation phase; never guess task progress from audio."""
    if state is AssistantState.SPEAKING:
        return 'speaking'
    if state in {AssistantState.WAKE_DETECTED, AssistantState.AUTHENTICATED, AssistantState.LISTENING}:
        return 'listening'
    if state in {AssistantState.AUTHENTICATING, AssistantState.TRANSCRIBING, AssistantState.THINKING,
                 AssistantState.UNDERSTANDING, AssistantState.EXECUTING, AssistantState.ACTING, AssistantState.OBSERVING}:
        return 'thinking'
    return 'idle'
