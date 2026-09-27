"""Bounded, thread-safe timing summaries; never records speech or identity data."""
from collections import defaultdict, deque
from contextlib import contextmanager
import threading
import time

class LatencyTracker:
    def __init__(self):
        self._values = defaultdict(lambda: deque(maxlen=100))
        self._lock = threading.Lock()

    @contextmanager
    def measure(self, stage):
        start = time.perf_counter()
        try:
            yield
        finally:
            with self._lock:
                self._values[stage].append((time.perf_counter()-start)*1000)

    def snapshot(self):
        with self._lock:
            return {name:{'count':len(values), 'last_ms':round(values[-1],1),
                          'p50_ms':round(sorted(values)[len(values)//2],1),
                          'p95_ms':round(sorted(values)[min(len(values)-1,int(len(values)*.95))],1)}
                    for name,values in self._values.items() if values}
