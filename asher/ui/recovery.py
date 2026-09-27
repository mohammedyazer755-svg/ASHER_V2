"""Safe, explicit next steps for common recoverable ASHER failures."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RecoveryAction:
    action: str
    label: str

    def to_dict(self) -> dict[str, str]:
        return {"action": self.action, "label": self.label}


_ACTIONS = {
    "ollama_unavailable": RecoveryAction("start_ollama", "Start Ollama Service"),
    "not_found": RecoveryAction("browse_app", "Browse App Path"),
    "executable_missing": RecoveryAction("browse_app", "Browse App Path"),
    "mic_disconnected": RecoveryAction("select_audio", "Select Audio Input"),
    "misunderstood_speech": RecoveryAction("edit_spoken_text", "Edit Spoken Text"),
}


def recovery_actions(error_code: str = "", message: str = "") -> tuple[RecoveryAction, ...]:
    code = str(error_code or "").casefold()
    text = str(message or "").casefold()
    action = _ACTIONS.get(code)
    if action is None and ("ollama" in text and any(word in text for word in ("unavailable", "not connected", "connection refused", "could not connect", "service is down"))):
        action = _ACTIONS["ollama_unavailable"]
    if action is None and ("voice input unavailable" in text or "no default input device" in text or "microphone disconnected" in text):
        action = _ACTIONS["mic_disconnected"]
    if action is None and ("could not find" in text and "application catalog" in text or "app not found" in text):
        action = _ACTIONS["not_found"]
    if action is None and any(phrase in text for phrase in ("not confident i heard", "misunderstood speech", "no speech detected")):
        action = _ACTIONS["misunderstood_speech"]
    return (action,) if action else ()
