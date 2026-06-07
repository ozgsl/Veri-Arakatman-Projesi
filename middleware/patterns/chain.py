"""
Design Pattern 1: CHAIN OF RESPONSIBILITY
Each handler decides to process or pass the log down the chain.
Used for the middleware pipeline: Filter → Anonymize → Enrich → Format
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any


class LogHandler(ABC):
    """Abstract base handler in the chain."""

    def __init__(self):
        self._next: Optional["LogHandler"] = None

    def set_next(self, handler: "LogHandler") -> "LogHandler":
        self._next = handler
        return handler

    @abstractmethod
    def process(self, log: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process this log. Return None to drop it, or modified log to continue."""
        pass

    def __call__(self, log: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        result = self.process(log)
        if result is None:
            return None  # Drop the log — stop the chain
        if self._next:
            return self._next(result)  # Pass to next handler via __call__
        return result
