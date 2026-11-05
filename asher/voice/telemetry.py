"""Bounded stage timings and counters; never accepts audio or transcript labels."""
from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import math
import threading
import time

from asher.core.cancellation import CancelledError
from asher.core.requests import current_request_id


STAGES = frozenset({"capture", "transcription", "model_load", "speaker_model_load",
                    "speaker_verification", "wake_inference", "controller", "tts_submit",
                    "tts_completion", "finalized_to_reply", "interruption", "device_recovery"})
COUNTERS = frozenset({"ptt_interruptions", "device_failures", "device_reopens", "final_commands",
                      "wake_detected", "wake_rejected", "clarification", "partial_transcript"})


@dataclass(frozen=True)
class StageTiming:
    stage: str
    request_id: str
    started_monotonic_ms: float
    elapsed_ms: float
    outcome: str


class LatencyTracker:
    def __init__(self, *, clock=time.perf_counter):
        self.now = clock
        self._values = defaultdict(lambda: deque(maxlen=100))
        self._events = deque(maxlen=500)
        self._counters = defaultdict(int)
        self._lock = threading.Lock()

    def record(self, stage, started, completed, *, request_id=None, outcome="completed"):
        if stage not in STAGES or outcome not in {"completed", "failed", "cancelled"}:
            raise ValueError("Unsupported voice timing stage or outcome")
        elapsed = max(0.0, (completed - started) * 1000)
        if not math.isfinite(elapsed) or not math.isfinite(started):
            raise ValueError("Voice timing must be finite")
        event = StageTiming(stage, request_id if request_id is not None else current_request_id(),
                            round(started * 1000, 3), round(elapsed, 3), outcome)
        with self._lock:
            if outcome == "completed":
                self._values[stage].append(elapsed)
            self._events.append(event)

    @contextmanager
    def measure(self, stage, *, request_id=None):
        started = self.now()
        outcome = "completed"
        try:
            yield
        except CancelledError:
            outcome = "cancelled"
            raise
        except BaseException:
            outcome = "failed"
            raise
        finally:
            self.record(stage, started, self.now(), request_id=request_id, outcome=outcome)

    def count(self, name):
        if name not in COUNTERS:
            raise ValueError("Unsupported voice counter")
        with self._lock:
            self._counters[name] += 1

    def counters(self):
        with self._lock:
            return dict(self._counters)

    def events(self):
        with self._lock:
            return [asdict(event) for event in self._events]

    def snapshot(self):
        with self._lock:
            return {name: {"count": len(values), "last_ms": round(values[-1], 1),
                           "p50_ms": round(sorted(values)[math.ceil(len(values) * .50) - 1], 1),
                           "p95_ms": round(sorted(values)[math.ceil(len(values) * .95) - 1], 1)}
                    for name, values in self._values.items() if values}
