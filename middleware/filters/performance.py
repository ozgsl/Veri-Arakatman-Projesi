"""
Performance Filter Handler
Drops logs that add no value for downstream microservices:
- DEBUG and INFO levels
- Docker/system noise (health checks, GC, heartbeats, config reloads)
This reduces throughput load and storage costs.
"""

import re
from typing import Dict, Any, Optional
from patterns.chain import LogHandler


# Keywords that mark a log as system noise (not business relevant)
NOISE_PATTERNS = re.compile(
    r'(health\s*check|gc\s*pause|connection\s*pool|heartbeat|config\s*reload'
    r'|heap:|uptime:|scheduled\s*job|container\s*health)',
    re.IGNORECASE
)

# Levels to drop for performance (no value to microservices)
DROP_LEVELS = {"DEBUG", "INFO"}


class PerformanceFilter(LogHandler):
    """
    Chain handler: drops low-priority and noisy logs.
    Attaches _drop_reason to dropped logs before returning None
    so the Observer can record it.
    """

    def process(self, log: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        level   = log.get("level", "INFO").upper()
        message = log.get("message", "")

        # Drop system/docker noise regardless of level
        if NOISE_PATTERNS.search(message):
            log["_drop_reason"] = "system-noise"
            return None

        # Drop DEBUG and INFO - they're informational only
        if level in DROP_LEVELS:
            log["_drop_reason"] = f"level-{level.lower()}"
            return None

        return log
