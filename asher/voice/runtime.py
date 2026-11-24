"""Explicit voice runtime orchestration; importing it never opens hardware."""

from __future__ import annotations

from contextvars import copy_context
from dataclasses import replace
from uuid import uuid4
from asher.core.requests import RequestContext, request_scope, current_request, current_request_id, cancellable_call, traced_result, RequestBusyError

import io
import array
import json
import math
import inspect
import os
import queue
import sys
import tempfile
import threading
import time
import wave
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from asher.agent.controller import CompanionController, CompanionReply
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.core.state import AssistantState, StateStore, state_for_outcome
from asher.types import ActionOutcome
from asher.voice.capture import AudioFrame, TurnCapture, VadConfig, VoiceActivityDetector
from asher.voice.pipeline import PipelineStatus, VoiceAccuracyPipeline
from asher.voice.transcription import FasterWhisperTranscriber, TranscriptionConfig
from asher.voice.types import TranscriptResult
from asher.voice.vocabulary import DynamicVocabulary
from asher.voice.wakeword import EnergyGate, TextWakeDetector


# VOICE-2C keeps wake and command capture as distinct acoustic turns.  The
# command endpoint is intentionally more tolerant than the standby/wake turn so
# ordinary sentence pauses do not split one request into multiple commands.
WAKE_TURN_VAD = VadConfig()

COMMAND_TURN_VAD = VadConfig(
    end_silence_ms=900,
    pre_roll_ms=240,
    max_turn_ms=15_000,
)


SLEEP_COMMANDS = frozenset(
    {
        "sleep",
        "go to sleep",
        "standby",
        "go to standby",
        "that's all",
        "thatâ€™s all",
        "nothing else",
    }
)


def normalized_pcm16_rms(pcm16: bytes | bytearray | memoryview) -> float:
    """Return bounded RMS for little-endian signed PCM16 without retaining it."""

    try:
        raw = memoryview(pcm16).cast("B")
        usable_bytes = raw.nbytes - (raw.nbytes % 2)
        if usable_bytes <= 0:
            return 0.0
        samples = array.array("h")
        samples.frombytes(raw[:usable_bytes])
        if sys.byteorder != "little":
            samples.byteswap()
    except (TypeError, ValueError, BufferError):
        return 0.0
    if not samples:
        return 0.0
    mean_square = sum(int(sample) * int(sample) for sample in samples) / len(samples)
    return max(0.0, min(1.0, math.sqrt(mean_square) / 32768.0))


class AudioBackend(Protocol):
    def frames(self, cancellation: CancellationToken | None = None): ...


class AudioDeviceError(RuntimeError):
    """Sanitized capture failure; incomplete audio must never be dispatched."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class SoundDeviceBackend:
    """16 kHz mono PCM stream with no recording retained beyond the turn."""

    def __init__(
        self,
        *,
        sample_rate: int = 16_000,
        block_samples: int = 320,
        device: int | str | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.block_samples = block_samples
        self.device = device
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=32)
        self._fault = threading.Event()

    def frames(self, cancellation: CancellationToken | None = None):
        try:
            import sounddevice as sd  # type: ignore[import-not-found]
        except ImportError as error:
            raise RuntimeError("sounddevice is required for voice mode") from error
        self.flush()
        self._fault.clear()
        def audio_callback(data, frames, time_info, status):
            if status:
                self._fault.set()
                return
            try:
                self._queue.put_nowait(bytes(data))
            except queue.Full:
                # Lost frames invalidate the whole turn, not just the meter.
                self._fault.set()
        try:
            with sd.RawInputStream(
                samplerate=self.sample_rate, blocksize=self.block_samples,
                channels=1, dtype="int16", device=self.device, callback=audio_callback,
            ) as stream:
                self._active_stream = stream
                last_frame = time.monotonic()
                while cancellation is None or not cancellation.cancelled:
                    if self._fault.is_set():
                        raise AudioDeviceError("input_overflow_or_status_error")
                    try:
                        data = self._queue.get(timeout=.05)
                    except queue.Empty:
                        if not stream.active or time.monotonic() - last_frame > 2.0:
                            raise AudioDeviceError("input_stream_stalled_or_disconnected")
                        continue
                    last_frame = time.monotonic()
                    yield AudioFrame(data, self.sample_rate)
        except AudioDeviceError:
            raise
        except Exception as error:
            if cancellation is not None and cancellation.cancelled:
                cancellation.raise_if_cancelled()
            raise AudioDeviceError("input_open_or_stream_failed") from error
        finally:
            self._active_stream = None
            self.flush()

    def flush(self) -> None:
        for _ in range(self._queue.maxsize):
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        self._fault.clear()


class CloudTranscriber:
    """Optional low-confidence fallback using the official audio transcription endpoint."""

    def __init__(self, model: str = "gpt-4o-transcribe", client: Any | None = None) -> None:
        self.model = model
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            from openai import OpenAI  # type: ignore[import-not-found]

            from asher.security.secrets import openai_key
            key = openai_key()
            if not key:
                raise RuntimeError("OPENAI_API_KEY is not configured")
            self._client = OpenAI(api_key=key, max_retries=0)
        return self._client

    @traced_result
    def transcribe(self, audio: Any, *, vocabulary=(), cancellation=None, **kwargs: Any) -> TranscriptResult:
        if cancellation is not None:
            cancellation.raise_if_cancelled()
        if hasattr(audio, "pcm16"):
            pcm = bytes(audio.pcm16)
        elif isinstance(audio, (str, os.PathLike)):
            try:
                with wave.open(str(audio), "rb") as reader:
                    pcm = reader.readframes(reader.getnframes())
            except (OSError, wave.Error) as error:
                raise RuntimeError("The temporary voice turn could not be read") from error
        else:
            pcm = bytes(audio)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(16_000)
            writer.writeframes(pcm)
        buffer.seek(0)
        buffer.name = "asher-low-confidence.wav"  # SDK uses this for multipart MIME.
        prompt = ", ".join(str(item) for item in vocabulary if str(item).strip())
        response = self.client.audio.transcriptions.create(
            model=self.model,
            file=buffer,
            language="en",
            prompt=prompt or None,
        )
        text = str(getattr(response, "text", response)).strip()
        from asher.voice.transcription import normalize_transcript_surface

        return TranscriptResult(
            raw_text=text,
            normalized_text=normalize_transcript_surface(text),
            acoustic_confidence=0.76,
            no_speech_probability=0.0,
            provider="openai-transcription",
            model=self.model,
            device="remote",
            metadata={"remote_fallback": True},
        )


class VoiceGuardVerifier(Protocol):
    def authenticate(self, pcm16: bytes, sample_rate: int) -> tuple[str | None, float, str]: ...


class WakeWordVerifier(Protocol):
    def verify(self, pcm16: bytes, sample_rate: int) -> tuple[bool, float, str]: ...


class FileVoiceGuardVerifier:
    """Inference adapter that deletes temporary audio immediately."""

    def __init__(
        self,
        model_path: str | Path,
        label_to_user: dict[str, str],
        *,
        extractor: Any,
        temp_root: str | Path | None = None,
        registry_path: str | Path | None = None,
        required_enrollments: set[str] | None = None,
        expected_dataset_fingerprint: str | None = None,
        expected_model_content_fingerprint: str | None = None,
    ) -> None:
        self.model_path = Path(model_path).resolve()
        self.label_to_user = dict(label_to_user)
        self.extractor = extractor
        self.temp_root = Path(temp_root) if temp_root else None
        self.registry_path = Path(registry_path).resolve() if registry_path else None
        self.required_enrollments = frozenset(required_enrollments or ())
        self.expected_dataset_fingerprint = expected_dataset_fingerprint
        self.expected_model_content_fingerprint = expected_model_content_fingerprint
        self._model: Any | None = None

    def _binding_is_current(self) -> bool:
        if self.registry_path is None:
            return True
        try:
            with self.registry_path.open("r", encoding="utf-8") as stream:
                registry = json.load(stream)
            if not isinstance(registry, Mapping):
                return False
            active_model = registry.get("active_model")
            if not isinstance(active_model, str) or Path(active_model).expanduser().resolve() != self.model_path:
                return False
            dataset_fingerprint = registry.get("active_model_dataset_fingerprint")
            content_fingerprint = registry.get("active_model_content_fingerprint")
            if (
                not self.expected_dataset_fingerprint
                or dataset_fingerprint != self.expected_dataset_fingerprint
                or not self.expected_model_content_fingerprint
                or content_fingerprint != self.expected_model_content_fingerprint
                or not self.model_path.is_file()
            ):
                return False
            users = registry.get("users")
            if not isinstance(users, Mapping):
                return False
            active_enrollments = {
                str(key)
                for key, value in users.items()
                if isinstance(value, Mapping)
                and value.get("user_id") == str(key)
                and value.get("role") in {"owner", "trusted"}
                and value.get("revoked_at") is None
            }
            if not self.required_enrollments.issubset(active_enrollments):
                return False

            from asher.voiceguard.enrollment import EnrollmentManager
            from asher.voiceguard.model import (
                CalibratedVoiceGuardModel,
                model_content_fingerprint,
            )

            current_model = CalibratedVoiceGuardModel.load(self.model_path)
            if (
                current_model.model_version != self.expected_model_content_fingerprint
                or model_content_fingerprint(current_model)
                != self.expected_model_content_fingerprint
            ):
                return False
            current_dataset = EnrollmentManager(
                self.registry_path.parent
            ).load_training_dataset()
            return current_dataset.fingerprint == self.expected_dataset_fingerprint
        except Exception:
            return False

    def _model_matches_expected_content(self, model: Any) -> bool:
        """Validate the exact in-memory model that will perform inference."""

        if self.expected_model_content_fingerprint is None:
            return True
        try:
            from asher.voiceguard.model import (
                CalibratedVoiceGuardModel,
                model_content_fingerprint,
            )

            return (
                isinstance(model, CalibratedVoiceGuardModel)
                and model.task == "speaker_auth"
                and model.model_version == self.expected_model_content_fingerprint
                and model_content_fingerprint(model)
                == self.expected_model_content_fingerprint
            )
        except Exception:
            return False

    def authenticate(self, pcm16: bytes, sample_rate: int) -> tuple[str | None, float, str]:
        from asher.voiceguard.model import CalibratedVoiceGuardModel

        if not self._binding_is_current():
            return None, 0.0, "VoiceGuard enrollment or active model changed; guest access only"
        candidate = self._model
        if candidate is None:
            try:
                candidate = CalibratedVoiceGuardModel.load(self.model_path)
            except Exception:
                return None, 0.0, "VoiceGuard enrollment or active model changed; guest access only"
        if not self._model_matches_expected_content(candidate):
            self._model = None
            return None, 0.0, "VoiceGuard enrollment or active model changed; guest access only"
        self._model = candidate
        self.temp_root and self.temp_root.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False, dir=self.temp_root)
        path = Path(handle.name)
        handle.close()
        try:
            _write_wav(path, pcm16, sample_rate)
            result = candidate.verify_wav(path, self.extractor)

            print(
                "[voiceguard_debug] "
                f"predicted={result.predicted_label!r} "
                f"score={result.score:.6f} "
                f"threshold={getattr(candidate, 'threshold', 0.0):.6f} "
                f"accepted={result.accepted} "
                f"reason={result.reason!r}",
                flush=True,
            )

            if (
                not self._model_matches_expected_content(candidate)
                or not self._binding_is_current()
            ):
                return None, 0.0, "VoiceGuard enrollment or active model changed; guest access only"
            user_id = self.label_to_user.get(result.predicted_label) if result.accepted else None
            return user_id, result.score, result.reason
        except Exception as exc:
            self._model = None
            return None, 0.0, f"VoiceGuard verification error: {exc}"
        finally:
            path.unlink(missing_ok=True)


def load_active_voiceguard_verifier(controller: CompanionController) -> FileVoiceGuardVerifier | None:
    """Load only a current identity-labelled speaker model, fail-closed.

    Old role-labelled models are deliberately rejected: a role such as
    ``trusted`` is not enough to identify which local user should receive a
    session. The model's authorized labels must be active user IDs in the
    current SQLite user store.
    """
    if os.getenv("ASHER_SHARED_VOICE", "0") == "1":
        return None

    root = (controller.config.runtime.root / "voiceguard").resolve()
    registry_path = root / "enrollment_registry.json"
    try:
        with registry_path.open("r", encoding="utf-8") as stream:
            registry = json.load(stream)
        model_value = registry.get("active_model") if isinstance(registry, dict) else None
        if not isinstance(model_value, str) or not model_value.strip():
            return None
        dataset_fingerprint = registry.get("active_model_dataset_fingerprint")
        content_fingerprint = registry.get("active_model_content_fingerprint")
        if (
            not isinstance(dataset_fingerprint, str)
            or len(dataset_fingerprint) != 64
            or not isinstance(content_fingerprint, str)
            or len(content_fingerprint) != 64
        ):
            return None
        model_path = Path(model_value).expanduser().resolve()
        models_root = (root / "models").resolve()
        if model_path != models_root and models_root not in model_path.parents:
            return None
        if not model_path.is_file():
            return None

        from asher.voiceguard.features import (
            SpeechBrainECAPAAdapter,
            StatisticalFeatureExtractor,
        )
        from asher.voiceguard.enrollment import EnrollmentManager
        from asher.voiceguard.model import (
            CalibratedVoiceGuardModel,
            model_content_fingerprint,
        )

        model = CalibratedVoiceGuardModel.load(model_path)
        if (
            model.task != "speaker_auth"
            or model.model_version != content_fingerprint
            or model_content_fingerprint(model) != content_fingerprint
        ):
            return None
        dataset = EnrollmentManager(root).load_training_dataset()
        if dataset.fingerprint != dataset_fingerprint:
            return None
        registry_users = registry.get("users")
        if not isinstance(registry_users, Mapping):
            return None
        active_voice_enrollments: set[str] = set()
        for registry_key, value in registry_users.items():
            if not isinstance(value, Mapping):
                return None
            user_id = value.get("user_id")
            role = value.get("role")
            session_ids = value.get("session_ids")
            if (
                not isinstance(user_id, str)
                or user_id != str(registry_key)
                or role not in {"owner", "trusted", "unknown"}
                or not isinstance(session_ids, list)
                or any(not isinstance(item, str) or not item for item in session_ids)
            ):
                return None
            if value.get("revoked_at") is None and role in {"owner", "trusted"}:
                active_voice_enrollments.add(user_id)
        active = {
            actor.user_id: actor
            for actor in controller.users.list_active()
            if actor.role.value in {"owner", "trusted"}
        }
        authorized = set(model.authorized_labels)
        if (
            not authorized
            or not authorized.issubset(active)
            or not authorized.issubset(active_voice_enrollments)
        ):
            return None
        expected_extractor_id = model.extractor_metadata.extractor_id

        if expected_extractor_id.startswith("speechbrain.ecapa:"):
            source = model.extractor_metadata.source
            if not isinstance(source, str) or not source.strip():
                return None

            extractor = SpeechBrainECAPAAdapter(
                source=source,
                device="cuda:0",
                savedir=root / "pretrained" / "ecapa-voxceleb",
            )
        else:
            extractor = StatisticalFeatureExtractor()

        if extractor.metadata.extractor_id != expected_extractor_id:
            return None
        return FileVoiceGuardVerifier(
            model_path,
            {label: label for label in model.classes if label in active},
            extractor=extractor,
            temp_root=controller.config.runtime.root / "voiceguard" / "tmp",
            registry_path=registry_path,
            required_enrollments=authorized,
            expected_dataset_fingerprint=dataset_fingerprint,
            expected_model_content_fingerprint=content_fingerprint,
        )
    except Exception:
        # A missing/corrupt/stale model must degrade to guest access, never to
        # an optimistic owner session.
        return None


_WAKE_WORD_REGISTRY_KEYS = frozenset(
    {
        "wake_word_model",
        "wake_word_model_dataset_fingerprint",
        "wake_word_model_content_fingerprint",
    }
)
_WAKE_WORD_CLASSES = frozenset({"wake_negative", "wake_positive"})
_WAKE_WORD_AUTHORIZED_LABELS = frozenset({"wake_positive"})
_WAKE_BINDING_REJECTED = (
    "The active wake-word model is unavailable, stale, or no longer bound to the current dataset"
)


def _registry_has_no_active_wake_artifact(registry_path: Path) -> bool:
    """Prove that transcript-only fallback is still allowed at decision time."""

    try:
        with registry_path.open("r", encoding="utf-8") as stream:
            registry = json.load(stream)
    except FileNotFoundError:
        return True
    except Exception:
        return False
    return isinstance(registry, Mapping) and not any(
        key in registry for key in _WAKE_WORD_REGISTRY_KEYS
    )


@dataclass(frozen=True)
class WakeWordModelBinding:
    """A registry-backed standby gate with an explicit no-model fallback.

    Transcript-only matching is allowed only when the registry proves that no
    wake artifact is active.  A partial, corrupt, stale, or otherwise invalid
    active binding is represented by ``active_artifact=True`` with no verifier
    and always rejects activation.
    """

    active_artifact: bool
    verifier: WakeWordVerifier | None = None
    registry_path: Path | None = None
    reason: str = _WAKE_BINDING_REJECTED

    def verify(self, pcm16: bytes, sample_rate: int) -> tuple[bool, float | None, str]:
        if self.active_artifact:
            if self.verifier is None:
                return False, 0.0, self.reason
            try:
                return self.verifier.verify(pcm16, sample_rate)
            except Exception:
                return False, 0.0, _WAKE_BINDING_REJECTED
        if self.registry_path is not None and not _registry_has_no_active_wake_artifact(
            self.registry_path
        ):
            return False, 0.0, _WAKE_BINDING_REJECTED
        return True, None, "No active trained wake-word artifact; transcript boundary matched"


class FileWakeWordVerifier:
    """Inference adapter for a content- and dataset-bound wake-word model."""

    def __init__(
        self,
        model_path: str | Path,
        *,
        extractor: Any,
        temp_root: str | Path | None = None,
        registry_path: str | Path | None = None,
        expected_dataset_fingerprint: str | None = None,
        expected_model_content_fingerprint: str | None = None,
    ) -> None:
        self.model_path = Path(model_path).resolve()
        self.extractor = extractor
        self.temp_root = Path(temp_root) if temp_root else None
        self.registry_path = Path(registry_path).resolve() if registry_path else None
        self.expected_dataset_fingerprint = expected_dataset_fingerprint
        self.expected_model_content_fingerprint = expected_model_content_fingerprint
        self._model: Any | None = None

    def _model_matches_expected_content(self, model: Any) -> bool:
        try:
            from asher.voiceguard.model import (
                CalibratedVoiceGuardModel,
                model_content_fingerprint,
            )

            if not isinstance(model, CalibratedVoiceGuardModel):
                return False
            if (
                model.task != "wake_word"
                or set(model.classes) != _WAKE_WORD_CLASSES
                or set(model.authorized_labels) != _WAKE_WORD_AUTHORIZED_LABELS
                or model.extractor_metadata.extractor_id
                != self.extractor.metadata.extractor_id
            ):
                return False
            if (
                len(model.coefficients) == 1
                and model.binary_positive_class != "wake_positive"
            ):
                return False
            if self.expected_model_content_fingerprint is None:
                return True
            return (
                model.model_version == self.expected_model_content_fingerprint
                and model_content_fingerprint(model)
                == self.expected_model_content_fingerprint
            )
        except Exception:
            return False

    def _binding_is_current(self) -> bool:
        if self.registry_path is None:
            return True
        try:
            with self.registry_path.open("r", encoding="utf-8") as stream:
                registry = json.load(stream)
            if not isinstance(registry, Mapping):
                return False
            active_model = registry.get("wake_word_model")
            if (
                not isinstance(active_model, str)
                or Path(active_model).expanduser().resolve() != self.model_path
                or registry.get("wake_word_model_dataset_fingerprint")
                != self.expected_dataset_fingerprint
                or registry.get("wake_word_model_content_fingerprint")
                != self.expected_model_content_fingerprint
                or not self.expected_dataset_fingerprint
                or not self.expected_model_content_fingerprint
                or not self.model_path.is_file()
            ):
                return False

            from asher.voiceguard.enrollment import EnrollmentManager
            from asher.voiceguard.model import CalibratedVoiceGuardModel

            current_model = CalibratedVoiceGuardModel.load(self.model_path)
            if not self._model_matches_expected_content(current_model):
                return False
            current_dataset = EnrollmentManager(
                self.registry_path.parent
            ).load_training_dataset()
            return current_dataset.fingerprint == self.expected_dataset_fingerprint
        except Exception:
            return False

    def verify(self, pcm16: bytes, sample_rate: int) -> tuple[bool, float, str]:
        """Verify one transient turn, rejecting every lifecycle/model error."""

        from asher.voiceguard.model import CalibratedVoiceGuardModel

        if not self._binding_is_current():
            return False, 0.0, _WAKE_BINDING_REJECTED
        candidate = self._model
        if candidate is None:
            try:
                candidate = CalibratedVoiceGuardModel.load(self.model_path)
            except Exception:
                return False, 0.0, _WAKE_BINDING_REJECTED
        if not self._model_matches_expected_content(candidate):
            self._model = None
            return False, 0.0, _WAKE_BINDING_REJECTED
        self._model = candidate
        path: Path | None = None
        try:
            if self.temp_root is not None:
                self.temp_root.mkdir(parents=True, exist_ok=True)
            handle = tempfile.NamedTemporaryFile(
                suffix=".wav",
                delete=False,
                dir=self.temp_root,
            )
            path = Path(handle.name)
            handle.close()
            _write_wav(path, pcm16, sample_rate)
            result = candidate.verify_wav(path, self.extractor)
            if (
                not self._model_matches_expected_content(candidate)
                or not self._binding_is_current()
            ):
                return False, 0.0, _WAKE_BINDING_REJECTED
            return bool(result.accepted), float(result.score), str(result.reason)
        except Exception:
            self._model = None
            return False, 0.0, _WAKE_BINDING_REJECTED
        finally:
            if path is not None:
                path.unlink(missing_ok=True)


def load_active_wake_word_binding(controller: CompanionController) -> WakeWordModelBinding:
    """Resolve the active wake artifact independently from speaker identity.

    A well-formed registry with no wake keys permits the legacy text boundary.
    Once any wake binding key exists, every field, model byte, extractor, and
    finalized-dataset fingerprint must validate or standby activation is
    rejected.
    """

    root = (controller.config.runtime.root / "voiceguard").resolve()
    registry_path = root / "enrollment_registry.json"
    try:
        with registry_path.open("r", encoding="utf-8") as stream:
            registry = json.load(stream)
    except FileNotFoundError:
        return WakeWordModelBinding(False, registry_path=registry_path)
    except Exception:
        return WakeWordModelBinding(True, registry_path=registry_path)
    if not isinstance(registry, Mapping):
        return WakeWordModelBinding(True, registry_path=registry_path)
    if not any(key in registry for key in _WAKE_WORD_REGISTRY_KEYS):
        return WakeWordModelBinding(False, registry_path=registry_path)

    try:
        model_value = registry.get("wake_word_model")
        dataset_fingerprint = registry.get("wake_word_model_dataset_fingerprint")
        content_fingerprint = registry.get("wake_word_model_content_fingerprint")
        if (
            not isinstance(model_value, str)
            or not model_value.strip()
            or not isinstance(dataset_fingerprint, str)
            or len(dataset_fingerprint) != 64
            or any(character not in "0123456789abcdef" for character in dataset_fingerprint.casefold())
            or not isinstance(content_fingerprint, str)
            or len(content_fingerprint) != 64
            or any(character not in "0123456789abcdef" for character in content_fingerprint.casefold())
        ):
            return WakeWordModelBinding(True, registry_path=registry_path)
        model_path = Path(model_value).expanduser().resolve()
        models_root = (root / "models").resolve()
        if (
            (model_path != models_root and models_root not in model_path.parents)
            or not model_path.is_file()
        ):
            return WakeWordModelBinding(True, registry_path=registry_path)

        from asher.voiceguard.enrollment import EnrollmentManager
        from asher.voiceguard.features import StatisticalFeatureExtractor
        from asher.voiceguard.model import CalibratedVoiceGuardModel

        extractor = StatisticalFeatureExtractor()
        verifier = FileWakeWordVerifier(
            model_path,
            extractor=extractor,
            temp_root=root / "tmp",
            registry_path=registry_path,
            expected_dataset_fingerprint=dataset_fingerprint,
            expected_model_content_fingerprint=content_fingerprint,
        )
        model = CalibratedVoiceGuardModel.load(model_path)
        if not verifier._model_matches_expected_content(model):
            return WakeWordModelBinding(True, registry_path=registry_path)
        dataset = EnrollmentManager(root).load_training_dataset()
        if dataset.fingerprint != dataset_fingerprint:
            return WakeWordModelBinding(True, registry_path=registry_path)
        verifier._model = model
        return WakeWordModelBinding(
            True,
            verifier=verifier,
            registry_path=registry_path,
            reason="Active trained wake-word artifact",
        )
    except Exception:
        return WakeWordModelBinding(True, registry_path=registry_path)


@dataclass(frozen=True)
class VoiceRuntimeEvent:
    kind: str
    message: str
    transcript: TranscriptResult | None = None
    reply: CompanionReply | None = None
    confidence: float | None = None
    request_id: str = ""


class VoiceRuntime:
    """Standby â†’ wake â†’ authenticated session â†’ command loop."""

    def __init__(
        self,
        controller: CompanionController,
        *,
        config: AsherConfig | None = None,
        backend: AudioBackend | None = None,
        transcriber: Any | None = None,
        cloud_transcriber: Any | None = None,
        vocabulary: DynamicVocabulary | None = None,
        wake_detector: Any | None = None,
        wake_word_binding: WakeWordModelBinding | None = None,
        voiceguard: VoiceGuardVerifier | None = None,
        tts: Any | None = None,
        active_window_seconds: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        on_event: Callable[[VoiceRuntimeEvent], None] | None = None,
    ) -> None:
        self.controller = controller
        self.config = config or controller.config
        project_root = Path(__file__).resolve().parents[2]
        self.vocabulary = vocabulary or DynamicVocabulary(
            contacts_path=project_root / "data" / "voice_contacts.json",
            applications_path=project_root / "data" / "apps.json",
        )
        self.backend = backend or SoundDeviceBackend(device=getattr(self.config, "microphone_index", None))
        from asher.voice.languages import transcription_preferences
        self.transcriber = transcriber or FasterWhisperTranscriber(transcription_preferences(self.config))
        self.cloud_transcriber = cloud_transcriber
        self.pipeline = VoiceAccuracyPipeline(
            self.transcriber,
            self.vocabulary,
            fallback_transcriber=cloud_transcriber,
            supported_languages=getattr(self.config,'speech_languages',('en',)),
        )
        self.wake_detector = wake_detector or TextWakeDetector()
        self._wake_word_binding_override = wake_word_binding
        self.energy_gate = EnergyGate()
        self.voiceguard = voiceguard
        if active_window_seconds is None:active_window_seconds=getattr(self.config,'voice_idle_seconds',30)
        if not 0 < active_window_seconds <= 300:
            raise ValueError("active_window_seconds must be positive")
        self.active_window_seconds = float(active_window_seconds)
        self._clock = clock
        if tts is None:
            from asher.voice.tts import build_default_tts

            tts = build_default_tts(selected_profile=self.config.voice_profile,
                                    neural_model_root=self.config.runtime.models/'kokoro')
        self.tts = tts
        self.on_event = on_event or (lambda event: None)
        loop = getattr(controller, "loop", None)
        self.states = getattr(loop, "states", None) or StateStore()
        self._stop = CancellationToken()
        self._turn_request = None
        self._capture_cancel = CancellationToken()
        self._ptt_requested = threading.Event()
        self._ptt_held = threading.Event()
        self._ptt_only = False
        self._recovery_stop = threading.Event()
        self._speech_generation = 0
        self._capture_timing = None
        self._utterance_finalized_at = None
        self._last_tts_speak_time = float('-inf')
        self._microphone_level_lock = threading.Lock()
        self._microphone_level = 0.0
        self._wake_fallback_announced = False
        self._shared_conversation_session = None
        self._conversation_session_lock = threading.RLock()
        self._wake_turn_vad = WAKE_TURN_VAD
        self._command_turn_vad = COMMAND_TURN_VAD
        from asher.voice.telemetry import LatencyTracker
        self.latency = LatencyTracker()
        self._streaming_wake = None
        silence = os.getenv("ASHER_WAKE_SILENCE_MS", "550")
        try:
            from dataclasses import replace
            self._wake_turn_vad = replace(WAKE_TURN_VAD, end_silence_ms=max(250, min(1000, int(silence))))
        except ValueError:
            pass

    @property
    def microphone_level(self) -> float:
        """Latest presentation-only live-microphone RMS scalar.

        No PCM is retained or published. TTS does not drive this value, so
        synthetic speech has no fabricated amplitude animation.
        """

        with self._microphone_level_lock:
            return self._microphone_level

    def _observe_microphone_frame(self, pcm16: bytes, *, speech_detected: bool) -> None:
        level = normalized_pcm16_rms(pcm16)
        with self._microphone_level_lock:
            if speech_detected:
                self._microphone_level = level
                return
            # Frames below the standby gate are presentation silence. Decay
            # quickly to an exact zero instead of preserving a noise floor.
            decayed = self._microphone_level * 0.45
            self._microphone_level = 0.0 if decayed < 0.005 else decayed

    def _reset_microphone_level(self) -> None:
        with self._microphone_level_lock:
            self._microphone_level = 0.0

    def cancel_current_turn(self, *, preserve_waiting_task=False):
        self._speech_generation += 1
        self._ptt_requested.clear()
        self._capture_cancel.cancel("Cancelled by user")
        active=getattr(getattr(self.controller,'loop',None),'active',None)
        protected=bool(preserve_waiting_task and active is not None and self._turn_request is not None
            and active.plan.request_id==self._turn_request.request_id and (active.paused or active.waiting_confirmation_id))
        if self._turn_request and not protected:
            self._turn_request.cancellation.cancel("Cancelled by user")
        self._ptt_held.clear()
        self._reset_microphone_level()
        self.tts.stop()

    def start_push_to_talk(self):
        if self._ptt_held.is_set() or self._stop.cancelled:
            return
        speaking = self._tts_is_speaking()
        with self.latency.measure("interruption"):
            self.cancel_current_turn(preserve_waiting_task=True)
        if speaking:
            self._last_tts_speak_time = self._clock()
            self.latency.count("ptt_interruptions")
            self._emit("barge_in", "Speech interrupted by push-to-talk; wait for the echo tail before speaking.")
        self._ptt_held.set()
        self._ptt_requested.set()

    def end_push_to_talk(self):
        self._ptt_held.clear()

    def _capture_push_to_talk(self, frames):
        from asher.voice.capture import CapturedTurn
        pcm = bytearray()
        sample_rate = 16000
        started = self.latency.now()
        self._capture_cancel = CancellationToken()
        echo_discarded = False
        released = False
        flush = getattr(self.backend, "flush", lambda: None)
        flush()
        try:
            for frame in frames:
                self._stop.raise_if_cancelled()
                if getattr(self.controller,'desktop_blocked',False):
                    self.cancel_current_turn();break
                self._capture_cancel.raise_if_cancelled()
                if not self._ptt_held.is_set():
                    released = True
                    break
                if self._ingestion_suspended():
                    echo_discarded = True
                    self._reset_microphone_level()
                    continue
                if echo_discarded:
                    flush()
                    echo_discarded = False
                    self._emit("ptt_ready", "Ready for a fresh push-to-talk command.")
                    continue
                if frame.sample_rate != 16000 or len(frame.pcm16) % 2:
                    raise AudioDeviceError("unsupported_sample_rate_or_pcm")
                sample_rate = frame.sample_rate
                pcm.extend(frame.pcm16)
                self._observe_microphone_frame(frame.pcm16, speech_detected=True)
                if len(pcm) >= sample_rate * 2 * 15:
                    break
        finally:
            self._capture_timing = (started, self.latency.now())
            self._utterance_finalized_at = self.latency.now()
            self._ptt_held.clear()
            self._reset_microphone_level()
        return CapturedTurn(bytes(pcm), sample_rate, len(pcm)//640, bool(pcm), False, finalized=released)

    def _dispatch_command(self, command, session, transcript):
        context = self._turn_request
        if context is None or context.cancellation.cancelled or not transcript.is_final:
            return None
        try:
            with request_scope(context):
                self._emit("transcript", command, transcript, confidence=transcript.acoustic_confidence)
                handle_text = self.controller.handle_text
                try:
                    parameters = inspect.signature(handle_text).parameters
                except (TypeError, ValueError):
                    parameters = {}
                with self.latency.measure("controller"):
                    if "source" in parameters:
                        reply = handle_text(command, session, source="speech",
                                            source_confidence=float(getattr(transcript, "acoustic_confidence", 1.0)))
                    else:
                        reply = handle_text(command, session)
                context.cancellation.raise_if_cancelled()
                if self._utterance_finalized_at is not None:
                    self.latency.record("finalized_to_reply", self._utterance_finalized_at, self.latency.now())
                self.latency.count("final_commands")
                self._emit("reply", reply.text, transcript, reply=reply)
                outcome = getattr(reply, "outcome", None)
                return_state = (state_for_outcome(outcome) if outcome in {
                    ActionOutcome.WAITING_OWNER, ActionOutcome.PAUSED, ActionOutcome.CANCELLED,
                    ActionOutcome.FAILED, ActionOutcome.DISPATCHED_UNVERIFIED,
                } else AssistantState.STANDBY if self._ptt_only else AssistantState.LISTENING)
                self._speak(reply.text, return_state=return_state)
                return reply
        except (CancelledError, RequestBusyError):
            return None

    def _run_push_to_talk(self, frames):
        try:
            turn = self._capture_push_to_talk(frames)
            if not turn.pcm16:
                return
            if not turn.finalized:
                self._emit("clarification", "The utterance was not finalized. Release push-to-talk and try again.")
                return
            session = self._authenticate_speaker(turn)
            result = self._transcribe_turn(turn)
            if result.may_execute:
                self._dispatch_command(result.executable_command, session, result.transcript)
            else:
                if result.status is PipelineStatus.NO_SPEECH:
                    self._emit('no_speech','No speech detected. Hold push-to-talk and speak after the ready indicator.')
                else:
                    self._emit("clarification", result.clarification or "Please repeat that.", result.transcript)
        except CancelledError:
            pass

    def stop(self) -> None:
        """Stop microphone and speech work without latching emergency stop.

        The controller's emergency-stop path remains separate and is used only
        for an explicit emergency command/button. Pausing ordinary listening
        must not disable the rest of the application.
        """

        self.cancel_current_turn()
        self._recovery_stop.set()
        self._stop.cancel("Voice runtime stopped")
        with self._conversation_session_lock:
            session = self._shared_conversation_session
            self._shared_conversation_session = None
        if session is not None:
            self.controller.sessions.invalidate(session.session_id)
            self.controller.working_memory.clear(session.session_id)
        self._reset_microphone_level()
        try:
            self.tts.stop()
        except Exception:
            pass

    def run_forever(self) -> None:
        """Reopen a failed stream at most twice, with no partial-turn replay."""
        try:
            self._prepare_voice()
            for attempt in range(3):
                self._stop.raise_if_cancelled()
                try:
                    self._run_stream()
                    return
                except AudioDeviceError as error:
                    self.cancel_current_turn()
                    self._reset_microphone_level()
                    self.latency.count("device_failures")
                    self._transition(AssistantState.OFFLINE, "Microphone unavailable; typed input remains available.", reason=error.code)
                    self._emit("device_error", error.code)
                    if attempt == 2:
                        self._emit("voice_unavailable", "Microphone recovery exhausted. Check the selected device and 16 kHz mono support; then restart voice input.")
                        return
                    self.latency.count("device_reopens")
                    with self.latency.measure("device_recovery"):
                        if self._recovery_stop.wait(.15):
                            return
        except (KeyboardInterrupt, CancelledError):
            self.stop()

    def _run_stream(self) -> None:
        """Run until stop or KeyboardInterrupt; all hardware is opened here."""
        frames = None
        try:
            self._stop.raise_if_cancelled()
            if getattr(self.controller,'desktop_blocked',False):return
            if self._ptt_only and not self._ptt_requested.is_set():
                # A release/cancel during model preparation must not turn a
                # one-shot PTT request into unsolicited standby listening.
                return
            frames = self.backend.frames(self._stop)
            active_session = None
            active_until = 0.0
            while not self._stop.cancelled:
                if self._ptt_requested.is_set():
                    self._ptt_requested.clear()
                    self._run_push_to_talk(frames)
                    if self._ptt_only:
                        return
                    continue
                if getattr(self.controller,'desktop_blocked',False):
                    active_session=None;active_until=0.0
                    self._transition(AssistantState.LOCKED,'Windows is locked; voice conversation ended.')
                    self._emit('standby','Windows is locked; start listening again after unlocking.')
                    break
                active = active_session is not None and self._clock() < active_until
                if self._tts_is_speaking():
                    self._transition(AssistantState.SPEAKING, "Speaking")
                elif not active:
                    active_session = None
                    active_until = 0.0
                    self._transition(AssistantState.STANDBY, "Standby: listening for Hey Asher")
                    self._emit("standby", "Standby: listening for Hey Asher")
                else:
                    self._transition(AssistantState.LISTENING, "Listening for your command")
                    self._emit("listening", "Listening for your command")

                if not active and self._streaming_wake is not None:
                    turn = self._capture_streaming_wake(frames)
                    if turn is not None:
                        self._accept_wake("Hey Asher detected by streaming WakeNet", confidence=self._streaming_wake.last_score)
                        active_session = self._authenticate_speaker(turn)
                        active_until = self._clock() + self.active_window_seconds
                        self._emit("listening", "Listening for your command")
                    continue
                turn = self._capture_trigger(
                    frames,
                    deadline=active_until if active else None,
                    vad_config=self._command_turn_vad if active else self._wake_turn_vad,
                )
                if turn is None:
                    if active and not self._stop.cancelled:
                        active_session = None
                        active_until = 0.0
                        self._transition(AssistantState.STANDBY, "Active listening timed out. Say Hey Asher when you need me.")
                        self._emit("standby", "Active listening timed out. Say Hey Asher when you need me.")
                    continue
                if not turn.pcm16:
                    continue

                result = None
                command = ""
                if active_session is None:
                    binding = (
                        self._wake_word_binding_override
                        if self._wake_word_binding_override is not None
                        else load_active_wake_word_binding(self.controller)
                    )
                    if binding.active_artifact:
                        wake_accepted, wake_score, _wake_reason = binding.verify(
                            turn.pcm16,
                            turn.sample_rate,
                        )
                        if not wake_accepted:
                            self._reject_wake(
                                "Wake phrase was not verified by the active wake-word model",
                                confidence=wake_score,
                            )
                            continue

                        # A trained acoustic wake turn is activation audio only.
                        # Never re-use or decode that buffer as the command: the
                        # next VAD turn is captured independently, which prevents
                        # a mis-decoded wake prefix from leaking into the request.
                        self._accept_wake(
                            "Hey Asher detected by the trained acoustic wake model",
                            confidence=wake_score,
                        )
                        active_session = self._authenticate_speaker(turn)
                        active_until = self._clock() + self.active_window_seconds
                        self._transition(AssistantState.LISTENING, "Listening for your command")
                        self._emit("listening", "Yes?")
                        self._speak("Yes?", return_state=AssistantState.LISTENING)
                        continue

                    # No personalized acoustic artifact exists yet. This is the
                    # explicitly degraded transcript-only wake fallback.
                    fallback_allowed, fallback_score, fallback_reason = binding.verify(
                        turn.pcm16,
                        turn.sample_rate,
                    )
                    if not fallback_allowed:
                        self._reject_wake(
                            fallback_reason,
                            confidence=fallback_score,
                        )
                        continue
                    self._announce_wake_fallback()
                    result = self._transcribe_turn(turn)

                    # Wake activation is a lower-risk boundary than command
                    # execution. A short phrase such as ``Hey Asher`` can be
                    # decoded correctly while still receiving a confidence
                    # score below the general command gate. Detect the wake
                    # phrase before applying that command-confidence gate.
                    # Speaker/session policy still runs after wake acceptance.
                    heard = result.transcript.normalized_text or result.transcript.raw_text
                    try:
                        wake = self.wake_detector.detect(heard, fuzzy=True)
                    except TypeError:
                        wake = self.wake_detector.detect(heard)
                    if not wake.detected:
                        self._transition(AssistantState.STANDBY, "Wake phrase not detected")
                        self._emit(
                            "wake_fallback_rejected"
                            if result.status is not PipelineStatus.ACCEPTED
                            else "wake_rejected",
                            result.clarification
                            or "Wake phrase not detected by transcript fallback",
                            result.transcript,
                            confidence=result.transcript.acoustic_confidence,
                        )
                        continue

                    self._accept_wake(
                        f"Hey Asher detected by transcript-only fallback ({wake.provider})",
                        transcript=result.transcript,
                        confidence=result.transcript.acoustic_confidence,
                    )

                    active_session = self._authenticate_speaker(
                        turn,
                        transcript=result.transcript,
                    )
                    active_until = self._clock() + self.active_window_seconds

                    # A low-confidence inline command may wake ASHER, but it is
                    # never executed. Capture a fresh command turn instead.
                    if not result.may_execute:
                        self._transition(AssistantState.LISTENING, "Listening for your command")
                        self._emit("listening", "Yes?", result.transcript)
                        self._speak("Yes?", return_state=AssistantState.LISTENING)
                        continue

                    command = wake.command
                    if not command:
                        self._transition(AssistantState.LISTENING, "Listening for your command")
                        self._emit("listening", "Yes?", result.transcript)
                        self._speak("Yes?", return_state=AssistantState.LISTENING)
                        continue
                else:
                    result = self._transcribe_turn(turn)
                    if not result.may_execute:
                        if result.status is PipelineStatus.NO_SPEECH:
                            self._emit('no_speech','No speech detected.')
                            continue
                        self._emit(
                            "clarification",
                            result.clarification or "Please repeat that.",
                            result.transcript,
                        )
                        self._speak(result.clarification or "Please repeat that.")
                        continue
                    heard = result.executable_command or ""
                    wake = self.wake_detector.detect(heard)
                    # Repeating the wake phrase inside an already-active session
                    # is harmless; strip it if Whisper decoded it correctly.
                    command = wake.command if wake.detected else heard

                assert result is not None
                command = command.strip()
                if not command:
                    self._transition(AssistantState.LISTENING, "Listening for your command")
                    continue

                # This is the only permanent final-user-transcript event.  Wake
                # candidates, rejected standby audio and low-confidence turns do
                # not use this event kind.  The event message is the canonical
                # command after wake-prefix removal/entity normalization.
                from asher.voice.languages import normalize_local_command
                if normalize_local_command(command).casefold().strip().rstrip(".,!?;:") in SLEEP_COMMANDS:
                    active_session = None
                    active_until = 0.0
                    self._emit("standby", "Going back to standby.", result.transcript)
                    self._speak("Going back to standby.", return_state=AssistantState.STANDBY)
                    continue
                reply = self._dispatch_command(command, active_session, result.transcript)
                if reply is None:
                    continue
                active_until = self._clock() + self.active_window_seconds
                if reply.confirmation_id:
                    self._emit("confirmation", "Open the desktop confirmation panel to approve this action.", result.transcript, reply=reply)
        except (KeyboardInterrupt, CancelledError):
            self.stop()
        finally:
            close = getattr(frames, "close", None)
            if callable(close):
                close()
            self._reset_microphone_level()

    def _prepare_voice(self) -> None:
        # Model loading happens in the runtime worker, before standby is announced.
        if os.getenv("ASHER_PRELOAD_VOICE", "1") == "1":
            load = getattr(self.transcriber, "load", None)
            if callable(load):
                self._emit("loading", "Preparing local speech recognition…")
                with self.latency.measure("model_load"):
                    load()
            extractor = None if os.getenv("ASHER_SHARED_VOICE", "0") == "1" else getattr(self.voiceguard, "extractor", None)
            warm = getattr(extractor, "_load", None)
            if callable(warm):
                self._emit("loading", "Preparing speaker verification…")
                try:
                    with self.latency.measure("speaker_model_load"):
                        warm()
                except Exception:
                    self._emit("guest", "Speaker model unavailable; private access stays locked")
        path = os.getenv("ASHER_WAKENET_MANIFEST", "").strip()
        if path:
            # Never bypass a stale/corrupt legacy wake binding.
            binding = self._wake_word_binding_override or load_active_wake_word_binding(self.controller)
            allowed, _, _ = binding.verify(b"", 16000) if not binding.active_artifact else (False, None, "")
            if allowed:
                try:
                    from asher.voice.streaming_wake import StreamingWakeNet
                    self._streaming_wake = StreamingWakeNet(path)
                    self._emit("wake_model", "Validated streaming WakeNet loaded")
                except Exception as error:
                    self._emit("wake_model_unavailable", f"Streaming model unavailable ({type(error).__name__}); retaining transcript fallback")

    def _capture_streaming_wake(self, frames):
        self._capture_cancel = CancellationToken()
        from asher.voice.capture import CapturedTurn
        detector = self._streaming_wake
        detector.reset()
        try:
            for frame in frames:
                self._stop.raise_if_cancelled()
                if getattr(self.controller, 'desktop_blocked', False):
                    detector.reset()
                    self._reset_microphone_level()
                    return None
                if self._ptt_requested.is_set() or self._capture_cancel.cancelled:
                    return None
                if self._ingestion_suspended():
                    self._reset_microphone_level()
                    detector.reset()
                    continue
                self._observe_microphone_frame(frame.pcm16, speech_detected=True)
                with self.latency.measure("wake_inference"):
                    detected = detector.feed(frame.pcm16, frame.sample_rate)
                if detected:
                    binding = self._wake_word_binding_override or load_active_wake_word_binding(self.controller)
                    allowed, _, _ = binding.verify(b"", 16000) if not binding.active_artifact else (False, None, "")
                    if not allowed:
                        raise ValueError("Legacy wake binding changed; reject streaming activation")
                    pcm = detector.audio
                    return CapturedTurn(pcm, 16000, len(pcm)//640, True, False)
            self.stop()
        except CancelledError:
            raise
        except AudioDeviceError:
            raise
        except Exception as error:
            self._streaming_wake = None
            self._emit("wake_model_unavailable", f"Streaming model stopped ({type(error).__name__}); retaining transcript fallback")
        return None

    def _transcribe_turn(self, turn: Any):
        if not getattr(turn, "finalized", True):
            from asher.voice.pipeline import VoicePipelineResult
            return VoicePipelineResult(PipelineStatus.PARTIAL, TranscriptResult("", "", is_final=False),
                                       clarification="The utterance ended before finalization; please try again.")
        context = RequestContext(str(uuid4()), CancellationToken())
        self._turn_request = context
        if self._capture_timing is not None:
            self.latency.record("capture", *self._capture_timing, request_id=context.request_id)
            self._capture_timing = None
        unlink = self._stop.add_callback(context.cancellation.cancel)
        def work():
            with request_scope(context):
                result = self._transcribe_scoped(turn)
                context.cancellation.raise_if_cancelled()
                return replace(result, transcript=replace(result.transcript, request_id=context.request_id))
        try:
            return cancellable_call(work, context.cancellation)
        finally:
            unlink()

    def _transcribe_scoped(self, turn: Any):
        """Transcribe one captured turn without retaining its temporary WAV."""

        # Faster-Whisper accepts a path/array rather than arbitrary PCM bytes.
        # Keep the turn in a short-lived WAV and remove it immediately after
        # local/optional remote transcription; no recording is retained.
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temporary:
            turn_path = Path(temporary.name)
        try:
            self._transition(AssistantState.TRANSCRIBING, "Understanding speech")
            self._emit("transcribing", "Understanding speech")
            _write_wav(turn_path, turn.pcm16, turn.sample_rate)
            with self.latency.measure("transcription"):
                return self.pipeline.process(
                    turn_path,
                    allow_remote_fallback=self.cloud_transcriber is not None,
                    cancellation=current_request().cancellation,
                    on_partial=self._partial_transcript,
                )
        finally:
            turn_path.unlink(missing_ok=True)

    def _partial_transcript(self, transcript: TranscriptResult) -> None:
        context = current_request()
        if context is None or context is not self._turn_request or context.cancellation.cancelled:
            return
        partial = replace(transcript, is_final=False, request_id=context.request_id)
        self._emit("partial_transcript", partial.normalized_text, partial)

    def _announce_wake_fallback(self) -> None:
        if self._wake_fallback_announced:
            return
        self._wake_fallback_announced = True
        self._emit(
            "wake_fallback",
            "Personalized wake model is not trained; using transcript-only wake fallback",
        )

    def _accept_wake(
        self,
        message: str,
        *,
        transcript: TranscriptResult | None = None,
        confidence: float | None = None,
    ) -> None:
        self._transition(AssistantState.WAKE_DETECTED, message)
        self._emit(
            "wake_detected",
            message,
            transcript,
            confidence=confidence,
        )

    def _reject_wake(
        self,
        message: str,
        *,
        transcript: TranscriptResult | None = None,
        confidence: float | None = None,
    ) -> None:
        self._transition(AssistantState.STANDBY, message)
        self._emit(
            "wake_rejected",
            message,
            transcript,
            confidence=confidence,
        )

    def _authenticate_speaker(
        self,
        turn: Any,
        *,
        transcript: TranscriptResult | None = None,
    ) -> Any:
        """Authenticate only after wake acceptance; wake is not authorization."""

        if os.getenv("ASHER_SHARED_VOICE", "0") == "1":
            with self._conversation_session_lock:
                self._stop.raise_if_cancelled()
                session = self._shared_conversation_session
                if session is None or not self.controller._active_session(session):
                    session = self.controller.create_shared_voice_session()
                    self._shared_conversation_session = session
            self._transition(AssistantState.LISTENING, "Shared microphone: ready for your command")
            self._emit("shared_voice", "Shared microphone enabled; speaker identity is not checked", transcript)
            return session
        self._transition(AssistantState.AUTHENTICATING, "Verifying speaker")
        self._emit("authenticating", "Verifying speaker", transcript)
        owner_id = None
        score = None
        reason = "VoiceGuard not enrolled; guest session"
        if self.voiceguard is not None:
            try:
                with self.latency.measure("speaker_verification"):
                    owner_id, score, reason = self.voiceguard.authenticate(
                        turn.pcm16,
                        turn.sample_rate,
                    )
            except Exception as exc:
                owner_id = None
                score = 0.0
                reason = f"VoiceGuard verification error: {exc}"
        actor = self.controller.users.get(owner_id) if owner_id else None
        if actor is not None and actor.role.value in {"owner", "trusted"}:
            session = self.controller.create_voice_session(actor)
            self._transition(
                AssistantState.AUTHENTICATED,
                "Speaker authenticated",
                actor_id=getattr(actor, "user_id", None),
                confidence=score,
            )
            self._emit("authenticated", reason, transcript, confidence=score)
            return session

        session = self.controller.create_guest_session()
        self._transition(
            AssistantState.LOCKED,
            "Private actions locked; guest conversation only",
            confidence=score,
        )
        self._emit(
            "guest",
            "Wake phrase heard, but speaker authentication did not grant private access.",
            transcript,
            confidence=score,
        )
        return session

    def _capture_trigger(self, frames, *, deadline=None, vad_config=None):
        self._capture_cancel = CancellationToken()
        started = self.latency.now()
        unlink = self._stop.add_callback(self._capture_cancel.cancel)
        try:
            return self._capture_trigger_active(frames, deadline=deadline, vad_config=vad_config)
        except CancelledError:
            self._stop.raise_if_cancelled()
            return None
        finally:
            self._capture_timing = (started, self.latency.now())
            self._utterance_finalized_at = self.latency.now()
            unlink()

    def _capture_trigger_active(
        self,
        frames: Any,
        *,
        deadline: float | None = None,
        vad_config: VadConfig | None = None,
    ):
        """Capture one VAD-bounded turn while preserving pre-trigger audio.

        The deadline applies only while waiting for speech to start. Once a
        user has started a turn, let endpointing finish it instead of truncating
        a sentence because the active-listening window expired mid-utterance.
        """
        flush_fn = getattr(self.backend, "flush", None)
        if callable(flush_fn):
            try:
                flush_fn()
            except Exception:
                pass

        config = vad_config or WAKE_TURN_VAD
        pre_roll: deque[AudioFrame] = deque(maxlen=config.pre_roll_frames)
        tts_was_speaking = self._tts_is_speaking()

        while not self._stop.cancelled:
            self._capture_cancel.raise_if_cancelled()
            if getattr(self.controller,'desktop_blocked',False):
                self.cancel_current_turn();return None
            if self._ptt_requested.is_set():
                return None
            if deadline is not None and self._clock() >= deadline:
                self._reset_microphone_level()
                return None
            try:
                frame = next(frames)
            except StopIteration:
                self.stop()
                return None

            if frame.sample_rate != config.sample_rate or len(frame.pcm16) % 2:
                raise AudioDeviceError("unsupported_sample_rate_or_pcm")

            is_speaking = self._tts_is_speaking()
            if tts_was_speaking and not is_speaking:
                if callable(flush_fn):
                    try:
                        flush_fn()
                    except Exception:
                        pass
                self._last_tts_speak_time = self._clock()
                pre_roll.clear()
                tts_was_speaking = False
                continue

            tts_was_speaking = is_speaking

            cooldown_active = (self._clock() - getattr(self, "_last_tts_speak_time", float("-inf"))) < 0.4
            if is_speaking or cooldown_active:
                pre_roll.clear()
                self._reset_microphone_level()
                continue

            speech_detected = self.energy_gate.detect(frame.pcm16).detected
            self._observe_microphone_frame(
                frame.pcm16,
                speech_detected=speech_detected,
            )
            if not speech_detected:
                pre_roll.append(frame)
                continue


            # Capture resumes after playback/echo cooldown. Stop any queued
            # speech before accepting the new command. Voice barge-in requires
            # echo cancellation; the desktop emergency shortcut stays available.
            try:
                self.tts.stop()
            except Exception:
                pass

            vad = VoiceActivityDetector(config)
            if pre_roll:
                # Calibrate only from frames that the cheap standby energy gate
                # already classified as non-speech. This gives TurnCapture a
                # local noise-floor estimate without retaining raw audio.
                vad.calibrate(tuple(pre_roll))
            capture = TurnCapture(vad)
            buffered = tuple(pre_roll)
            pre_roll.clear()

            interrupted = False
            def remaining_frames():
                nonlocal interrupted
                yield from buffered
                yield frame
                for _ in range(capture.config.max_turn_frames - len(buffered) - 1):
                    if self._stop.cancelled or self._capture_cancel.cancelled or getattr(self.controller,'desktop_blocked',False):
                        interrupted = True
                        return
                    try:
                        next_frame = next(frames)
                    except StopIteration:
                        return
                    if next_frame.sample_rate != config.sample_rate or len(next_frame.pcm16) % 2:
                        raise AudioDeviceError("unsupported_sample_rate_or_pcm")
                    if self._ingestion_suspended() or self._ptt_requested.is_set():
                        interrupted = True
                        self._reset_microphone_level()
                        return
                    next_frame_detected = self.energy_gate.detect(
                        next_frame.pcm16
                    ).detected
                    self._observe_microphone_frame(
                        next_frame.pcm16,
                        speech_detected=next_frame_detected,
                    )
                    yield next_frame

            try:
                captured = capture.capture(remaining_frames(), cancellation=self._capture_cancel)
                return None if interrupted else captured
            finally:
                self._reset_microphone_level()
        self._reset_microphone_level()
        raise CancelledError(self._stop.reason)

    def _speak(
        self,
        text: str,
        *,
        return_state: AssistantState = AssistantState.LISTENING,
    ) -> None:
        clean = str(text).strip()
        if not clean or self._stop.cancelled:
            return
        self._speech_generation += 1
        generation = self._speech_generation
        submitted_at = self.latency.now()
        self._transition(
            AssistantState.SPEAKING,
            "Speaking",
            voice_profile=getattr(self.tts, "selected_profile_name", None),
        )
        self._emit("speaking", clean)
        try:
            with self.latency.measure("tts_submit"):
                handle = self.tts.speak_async(clean, interrupt=True)
        except Exception as error:
            # Speech failure must not discard the text reply or stop listening.
            self._transition(
                AssistantState.ERROR,
                "Speech output unavailable",
                error=type(error).__name__,
            )
            self._emit("speech_error", f"Speech output unavailable: {type(error).__name__}")
            return

        wait = getattr(handle, "wait", None)
        if callable(wait):
            watcher = threading.Thread(
                target=copy_context().run,
                args=(self._watch_speech, handle, return_state, generation, submitted_at),
                name="asher-tts-state",
                daemon=True,
            )
            watcher.start()
        else:
            # Lightweight test/fallback providers may not return a waitable
            # handle. The next real runtime event will advance the state.
            self._transition(return_state, "Ready")

    def _watch_speech(self, handle: Any, return_state: AssistantState, generation=None, submitted_at=None) -> None:
        try:
            result = handle.wait()
        except Exception as error:
            if self._stop.cancelled or (generation is not None and generation != self._speech_generation):
                return
            self._transition(
                AssistantState.ERROR,
                "Speech output failed",
                error=type(error).__name__,
            )
            self._emit("speech_error", f"Speech output unavailable: {type(error).__name__}")
            return
        if submitted_at is not None:
            outcome = "cancelled" if getattr(result, "cancelled", False) else "completed" if getattr(result, "success", False) else "failed"
            self.latency.record("tts_completion", submitted_at, self.latency.now(), outcome=outcome)
        if self._stop.cancelled or (generation is not None and generation != self._speech_generation):
            return
        if result is not None and not getattr(result, "success", False):
            if getattr(result, "cancelled", False):
                return
            self._transition(
                AssistantState.ERROR,
                "Speech output failed",
                error=getattr(result, "error", None),
            )
            self._emit("speech_error", "Speech output failed")
            return
        self._transition(return_state, "Ready")
        self._emit("speech_finished", "Speech finished")

    def _tts_is_speaking(self) -> bool:
        try:
            speaking = bool(getattr(self.tts, "is_speaking", False))
            if speaking:
                self._last_tts_speak_time = self._clock()
            return speaking
        except Exception:
            return False

    def _ingestion_suspended(self):
        return self._tts_is_speaking() or self._clock() - self._last_tts_speak_time < .4

    def _transition(self, state: AssistantState, message: str, **details: Any) -> None:
        context = current_request()
        if context and context.cancellation.cancelled:
            return
        self.states.transition(state, message, **details)

    def _emit(self, kind: str, message: str, transcript: TranscriptResult | None = None, *, reply: CompanionReply | None = None, confidence: float | None = None) -> None:
        context = current_request()
        if context and context.cancellation.cancelled:
            return
        if kind in {"wake_detected", "wake_rejected", "clarification", "partial_transcript"}:
            self.latency.count(kind)
        self.on_event(VoiceRuntimeEvent(kind, message, transcript, reply, confidence, current_request_id() or (transcript.request_id if transcript else "")))


def _write_wav(path: Path, pcm16: bytes, sample_rate: int) -> None:
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm16)

