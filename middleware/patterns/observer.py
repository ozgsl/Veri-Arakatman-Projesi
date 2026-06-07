"""
Design Pattern 3: OBSERVER
The pipeline emits events. Observers (stats collector, dropped-log recorder)
subscribe and react without coupling to the pipeline logic.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List
from collections import defaultdict
import time
import threading


class PipelineEvent:
    RECEIVED  = "received"
    DROPPED   = "dropped"
    PROCESSED = "processed"
    ANONYMIZED = "anonymized"


class Observer(ABC):
    @abstractmethod
    def update(self, event: str, log: Dict[str, Any]):
        pass


class MetricsObserver(Observer):
    """Collects pipeline performance statistics."""

    def __init__(self):
        self._lock   = threading.Lock()
        self._counts = defaultdict(int)
        self._start  = time.time()
        self._drop_reasons = defaultdict(int)

    def update(self, event: str, log: Dict[str, Any]):
        with self._lock:
            self._counts[event] += 1
            if event == PipelineEvent.DROPPED:
                reason = log.get("_drop_reason", "unknown")
                self._drop_reasons[reason] += 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            elapsed = time.time() - self._start
            received = self._counts[PipelineEvent.RECEIVED]
            processed = self._counts[PipelineEvent.PROCESSED]
            dropped   = self._counts[PipelineEvent.DROPPED]
            tps       = received / elapsed if elapsed > 0 else 0
            return {
                "uptime_sec":     round(elapsed, 1),
                "received":       received,
                "processed":      processed,
                "dropped":        dropped,
                "drop_rate_pct":  round(dropped / received * 100, 1) if received else 0,
                "throughput_tps": round(tps, 1),
                "drop_reasons":   dict(self._drop_reasons),
            }


class DroppedLogObserver(Observer):
    """Keeps a small ring-buffer of recently dropped logs for auditability."""

    def __init__(self, max_size=200):
        self._max  = max_size
        self._buf: List[Dict] = []
        self._lock = threading.Lock()

    def update(self, event: str, log: Dict[str, Any]):
        if event != PipelineEvent.DROPPED:
            return
        with self._lock:
            if len(self._buf) >= self._max:
                self._buf.pop(0)
            self._buf.append({
                "timestamp": log.get("timestamp"),
                "level":     log.get("level"),
                "reason":    log.get("_drop_reason"),
                "message":   log.get("message", "")[:120],
            })

    def recent(self, n=50) -> List[Dict]:
        with self._lock:
            return list(self._buf[-n:])


class EventBus:
    """Simple synchronous event bus (Observable side)."""

    def __init__(self):
        self._observers: List[Observer] = []

    def subscribe(self, observer: Observer):
        self._observers.append(observer)

    def publish(self, event: str, log: Dict[str, Any]):
        for obs in self._observers:
            obs.update(event, log)
