"""Local/API planner providers with strict structured output and safe fallback."""

from __future__ import annotations

from asher.core.requests import cancellable_call, check_request, close_on_cancel, current_request
from asher.core.cancellation import CancelledError

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

from asher.brain.personality import SYSTEM_PERSONALITY
from asher.brain.plans import PLAN_JSON_SCHEMA, ProposedPlan, validate_plan_payload
from asher.core.redaction import redact_text
from asher.tools.registry import ToolRegistry


class ProviderError(RuntimeError):
    pass


class PlannerProvider(Protocol):
    name: str
    offline: bool

    def plan(self, command: str, *, context: dict[str, Any], tool_schemas: list[dict[str, Any]], registry: ToolRegistry, on_token=None) -> ProposedPlan: ...


class _PlanResponseTokenStream:
    """Extract only the JSON response string; never stream planner/tool fields."""

    _marker = re.compile(r'(?<!\\)"response"\s*:\s*"')
    _escapes = {'"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t'}

    def __init__(self, callback):
        self.callback = callback
        self.buffer = ''
        self.position = None
        self.closed = False
        self.high_surrogate = None

    def feed(self, fragment):
        if not self.callback or self.closed:
            return
        self.buffer += str(fragment)
        if self.position is None:
            marker = self._marker.search(self.buffer)
            if not marker:
                return
            self.position = marker.end()
        emitted = []
        while self.position < len(self.buffer):
            char = self.buffer[self.position]
            if char == '"':
                self.closed = True
                break
            if char == '\\':
                if self.position + 1 >= len(self.buffer):
                    break
                escape = self.buffer[self.position + 1]
                if escape == 'u':
                    if self.position + 6 > len(self.buffer):
                        break
                    try:
                        codepoint = int(self.buffer[self.position + 2:self.position + 6], 16)
                    except ValueError:
                        self.position += 2
                        continue
                    self.position += 6
                    if 0xD800 <= codepoint <= 0xDBFF:
                        self.high_surrogate = codepoint
                        continue
                    if 0xDC00 <= codepoint <= 0xDFFF and self.high_surrogate is not None:
                        emitted.append(chr(0x10000 + ((self.high_surrogate - 0xD800) << 10) + codepoint - 0xDC00))
                        self.high_surrogate = None
                    else:
                        if self.high_surrogate is not None:
                            emitted.append('\ufffd')
                            self.high_surrogate = None
                        emitted.append(chr(codepoint))
                    continue
                emitted.append(self._escapes.get(escape, escape))
                self.position += 2
                continue
            if self.high_surrogate is not None:
                emitted.append('\ufffd')
                self.high_surrogate = None
            emitted.append(char)
            self.position += 1
        if emitted:
            try:
                self.callback(''.join(emitted))
            except Exception:
                # A disconnected view must not fail a request or its validation.
                pass


SYSTEM_INSTRUCTIONS = """
You are the planning component of ASHER. Return only the supplied strict JSON
schema. Choose only tools listed in the schema. Never execute shell commands,
invent tools, expose secrets, or claim that a tool succeeded. Preserve contact
names and message text. Use the smallest ordered plan. Consequential tools
must remain separate steps so the local policy layer can preview and confirm.
Give every step a unique short id and let depends_on reference only earlier
step ids. For a request that only needs a conversational answer, put the
complete answer in response and set steps to an empty array. Never invent a
placeholder tool such as none, no_tool, null, or n/a. Use only the minimal
context supplied by the application.
For conversation, answer the actual question directly in natural spoken language.
Default to 1-3 concise sentences, expanding when asked for details. Ask at most
one useful follow-up question. Avoid markdown tables or long lists in spoken
replies. Use supplied recent conversation to resolve references. Do not replace
an answer with generic reassurance. Emotional guidance is tentative style advice,
not evidence about the user's mental state. Do not claim sensory access you lack.
""".strip() + "\n" + SYSTEM_PERSONALITY


class OpenAIResponsesProvider:
    name = "openai_responses"
    offline = False

    def __init__(self, model: str = "gpt-5.6-luna", *, reasoning_model: str = "gpt-5.6-terra", timeout: float = 25.0, client: Any | None = None) -> None:
        self.model = model
        self.reasoning_model = reasoning_model
        self.timeout = timeout
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            try:
                from openai import OpenAI  # type: ignore[import-not-found]
            except ImportError as error:
                raise ProviderError("OpenAI Python SDK is not installed") from error
            if not os.getenv("OPENAI_API_KEY", "").strip():
                raise ProviderError("OPENAI_API_KEY is not configured")
            self._client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=self.timeout, max_retries=0)
        return self._client

    def plan(self, command: str, *, context: dict[str, Any], tool_schemas: list[dict[str, Any]], registry: ToolRegistry, on_token=None) -> ProposedPlan:
        complexity = len(command.split()) > 14 or any(word in command.casefold() for word in ("why", "emotion", "frustrated", "several", "plan"))
        model = self.reasoning_model if complexity else self.model
        prompt_context = {key: value for key, value in context.items() if key not in {"session", "local_conversation"}}
        kwargs: dict[str, Any] = {
            "model": model,
            "instructions": SYSTEM_INSTRUCTIONS,
            "input": f"Minimal context: {json.dumps(prompt_context, ensure_ascii=False, default=str)}\nUser request: {redact_text(command)}",
            "text": {"format": {"type": "json_schema", "name": "asher_plan", "schema": PLAN_JSON_SCHEMA, "strict": True}},
            "tools": tool_schemas,
            "store": False,
        }
        # GPT-5.6 supports intentional effort levels; low keeps routine voice
        # requests responsive while Terra receives medium effort for complex goals.
        kwargs["reasoning"] = {"effort": "medium" if complexity else "low"}
        if current_request() or on_token is not None:
            kwargs["stream"] = True
        try:
            check_request()
            response = self.client.responses.create(**kwargs)
            check_request()
            unlink = close_on_cancel(response)
            try:
                raw = getattr(response, "output_text", "") or ""
                if not raw and kwargs.get("stream") and hasattr(response, '__iter__'):
                    chunks = []
                    completed = False
                    token_stream = _PlanResponseTokenStream(on_token)
                    for event in response:
                        check_request()
                        kind = getattr(event, 'type', '')
                        if kind == 'response.output_text.delta':
                            chunks.append(event.delta)
                            token_stream.feed(event.delta)
                        elif kind == 'response.completed':
                            completed = True
                            raw = getattr(event.response, 'output_text', '') or ''.join(chunks)
                        elif kind in {'error', 'response.failed', 'response.incomplete'}:
                            raise ProviderError('OpenAI stream did not complete')
                    if not completed:
                        raise ProviderError('OpenAI stream ended before completion')
            finally:
                unlink()
                close = getattr(response, 'close', None)
                if callable(close):
                    close()
            if not raw and hasattr(response, "model_dump"):
                raw = _extract_output_text(response.model_dump())
            payload = json.loads(raw)
            return validate_plan_payload(payload, registry, provider=self.name, offline=False)
        except CancelledError:
            raise
        except Exception as error:
            if isinstance(error, ProviderError):
                raise
            raise ProviderError(f"OpenAI planner failed: {type(error).__name__}") from error



_NO_TOOL_SENTINELS = {"none", "no_tool", "no-tool", "null", "n/a"}


def _normalize_local_no_tool_response(payload: Any) -> Any:
    """Collapse one harmless local-model no-tool placeholder into no steps.

    The strict validator remains authoritative for every real tool call. This
    adapter only handles the common structured-output mistake where a local
    model emits a single `tool: none` placeholder for a pure conversation.
    """

    if not isinstance(payload, dict):
        return payload
    response = payload.get("response")
    raw_steps = payload.get("steps")
    if not isinstance(response, str) or not response.strip():
        return payload
    if not isinstance(raw_steps, list) or len(raw_steps) != 1:
        return payload
    step = raw_steps[0]
    if not isinstance(step, dict):
        return payload
    name = step.get("tool") or step.get("name")
    if not isinstance(name, str) or name.strip().casefold() not in _NO_TOOL_SENTINELS:
        return payload
    if step.get("arguments", {}) != {}:
        return payload
    if step.get("depends_on", []) != []:
        return payload

    normalized = dict(payload)
    normalized["steps"] = []
    return normalized


def _ensure_local_ollama_started(base_url: str) -> bool:
    import shutil
    import subprocess
    from pathlib import Path
    host = (urlparse(base_url).hostname or "").casefold().strip("[]")
    if host not in {"localhost", "127.0.0.1", "::1"}:
        return False
    binary = shutil.which("ollama")
    installed = Path(os.getenv("LOCALAPPDATA", ".")) / "Programs/Ollama/ollama.exe"
    if binary is None and installed.is_file():
        binary = str(installed)
    if binary is None:
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen([binary, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        return True
    except Exception:
        return False


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen3.5:9b",
        timeout: float = 60.0,
        *,
        offline: bool | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        host = (urlparse(self.base_url).hostname or "").casefold().strip("[]")
        self.offline = host in {"localhost", "127.0.0.1", "::1"} if offline is None else bool(offline)

    def plan(self, command: str, *, context: dict[str, Any], tool_schemas: list[dict[str, Any]], registry: ToolRegistry, on_token=None) -> ProposedPlan:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {"role": "user", "content": f"Minimal context: {json.dumps({key: value for key, value in context.items() if key != 'session' and (key != 'local_conversation' or self.offline)}, ensure_ascii=False, default=str)}\nUser request: {redact_text(command)}"},
            ],
            "format": PLAN_JSON_SCHEMA,
            "stream": current_request() is not None or on_token is not None,
            # Qwen3.5 supports a thinking channel. Planning here already uses a
            # strict local schema, so disable long hidden reasoning for the
            # routine planner path to keep voice/text latency predictable.
            "think": False,
            "options": {"temperature": 0, "num_predict": 700, "num_ctx": 8192},
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(2):
            check_request()
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    unlink = close_on_cancel(response)
                    try:
                        check_request()
                        if body['stream'] and hasattr(response, '__iter__'):
                            chunks = []
                            completed = False
                            token_stream = _PlanResponseTokenStream(on_token)
                            for line in response:
                                check_request()
                                if not line.strip():
                                    continue
                                part = json.loads(line)
                                if part.get('error'):
                                    raise ProviderError('Ollama stream failed')
                                content_chunk = part.get('message', {}).get('content', '')
                                chunks.append(content_chunk)
                                token_stream.feed(content_chunk)
                                completed = completed or bool(part.get('done'))
                            if not completed:
                                raise ProviderError('Ollama stream ended before completion')
                            payload = {'message': {'content': ''.join(chunks)}}
                        else:
                            payload = json.loads(response.read().decode('utf-8'))
                    finally:
                        unlink()
                content = payload.get("message", {}).get("content", "")
                if not content:
                    raise ProviderError("Ollama returned no message content")
                parsed = _normalize_local_no_tool_response(json.loads(content))
                return validate_plan_payload(parsed, registry, provider=self.name, offline=True)
            except (ProviderError, CancelledError):
                raise
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    raise ProviderError(f"Ollama model '{self.model}' or endpoint not found; run SETUP_BRAIN.cmd") from error
                raise ProviderError(f"Ollama HTTP {error.code}; run SETUP_BRAIN.cmd to test model compatibility") from error
            except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as error:
                check_request()
                if attempt == 0 and self.offline and _ensure_local_ollama_started(self.base_url):
                    import time
                    for _ in range(10):
                        check_request()
                        time.sleep(0.3)
                        try:
                            with urllib.request.urlopen(f"{self.base_url}/api/tags", timeout=1):
                                break
                        except Exception:
                            continue
                    continue
                raise ProviderError(f"Ollama planner unavailable: {type(error).__name__}") from error
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
                raise ProviderError(f"Ollama planner unavailable: {type(error).__name__}") from error
            except Exception as error:
                raise ProviderError(f"Ollama planner failed: {type(error).__name__}") from error
        raise ProviderError("Ollama planner unavailable after retry")


@dataclass
class HybridPlanner:
    deterministic: Any
    registry: ToolRegistry
    openai: OpenAIResponsesProvider | None = None
    ollama: OllamaProvider | None = None
    online_enabled: bool = True
    last_provider: str = "deterministic"
    offline: bool = True
    last_error: str = ""

    def plan(self, command: str, *, context: dict[str, Any] | None = None, on_token=None) -> ProposedPlan:
        self.last_error = ""
        context = context or {}
        from asher.agent.routines import plan_local_routine
        registry_get = getattr(self.registry, "get", None)
        routine = plan_local_routine(command, available_tools={
            name for name in ("routine.approve", "app.open", "browser.navigate", "system.set_volume", "memory.search")
            if callable(registry_get) and registry_get(name) is not None
        })
        if routine is not None:
            self.last_provider = routine.provider
            self.offline = True
            return routine
        deterministic = self.deterministic.plan(
            command,
            last_app=str(context.get("last_app", "")),
            last_contact=str(context.get("last_contact", "")),
            last_search_query=str(context.get("last_search_query", "")),
        )
        if deterministic is not None:
            self.last_provider = "deterministic"
            self.offline = True
            return deterministic

        errors: list[str] = []
        session = context.get("session")
        schemas = self.registry.schemas_for(session) if session is not None else []
        providers: list[PlannerProvider] = []
        if self.openai is not None and self.online_enabled:
            providers.append(self.openai)
        if self.ollama is not None:
            providers.append(self.ollama)
        for provider in providers:
            try:
                check_request()
                def invoke_provider():
                    kwargs = {"context": context, "tool_schemas": schemas, "registry": self.registry}
                    if on_token is not None:
                        kwargs["on_token"] = on_token
                    return provider.plan(command, **kwargs)
                result = cancellable_call(invoke_provider)
                check_request()
                self.last_provider = provider.name
                self.offline = provider.offline
                return result
            except (ProviderError, TypeError) as error:
                errors.append(str(error))
        self.last_error = "; ".join(errors)
        self.last_provider = "fallback"
        self.offline = True
        return ProposedPlan(
            goal=command,
            response="My conversation model is not connected. Run SETUP_BRAIN.cmd in the ASHER folder to connect it. App opening, searches, volume and the clock still work.",
            provider="fallback",
            offline=True,
        )


def _extract_output_text(payload: dict[str, Any]) -> str:
    for item in payload.get("output", []):
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                return str(content.get("text", ""))
    return ""
