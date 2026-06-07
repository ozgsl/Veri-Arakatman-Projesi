"""
Design Pattern 2: STRATEGY
Defines a family of formatting algorithms. The formatter is selected at runtime
based on the consumer role: dev→JSON, cybersec→CSV, sysadmin→HTML.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
import json
import csv
import io
import html


class FormatterStrategy(ABC):
    """Abstract strategy for log formatting."""

    @abstractmethod
    def format(self, log: Dict[str, Any]) -> str:
        pass

    @property
    @abstractmethod
    def extension(self) -> str:
        pass


class JSONFormatter(FormatterStrategy):
    """Developer role: clean, structured JSON."""

    def format(self, log: Dict[str, Any]) -> str:
        return json.dumps(log, ensure_ascii=False, indent=2)

    @property
    def extension(self) -> str:
        return "json"


class CSVFormatter(FormatterStrategy):
    """Cybersecurity role: flat CSV for SIEM/spreadsheet tools."""

    FIELDS = ["timestamp", "level", "category", "source", "session_id",
              "transaction_id", "ip", "message", "severity_score",
              "kvkk_anonymized", "tags"]

    def format(self, log: Dict[str, Any]) -> str:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=self.FIELDS, extrasaction="ignore",
                                lineterminator="\n")
        row = {k: log.get(k, "") for k in self.FIELDS}
        # Flatten list fields
        if isinstance(row.get("tags"), list):
            row["tags"] = "|".join(row["tags"])
        writer.writerow(row)
        return buf.getvalue().rstrip()

    @property
    def extension(self) -> str:
        return "csv"


class HTMLFormatter(FormatterStrategy):
    """System admin role: human-readable HTML rows for dashboards."""

    LEVEL_COLORS = {
        "CRITICAL": "#ff4444",
        "ERROR":    "#ff8800",
        "WARNING":  "#ffcc00",
        "INFO":     "#44aaff",
        "DEBUG":    "#aaaaaa",
    }

    def format(self, log: Dict[str, Any]) -> str:
        level   = log.get("level", "INFO")
        color   = self.LEVEL_COLORS.get(level, "#ffffff")
        tags    = log.get("tags", [])
        tag_str = " ".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags)
        score   = log.get("severity_score", 0)

        return (
            f'<tr class="log-row level-{level.lower()}">'
            f'<td class="ts">{html.escape(str(log.get("timestamp","")))}</td>'
            f'<td class="level" style="color:{color}"><b>{html.escape(level)}</b></td>'
            f'<td class="cat">{html.escape(str(log.get("category","GENERAL")))}</td>'
            f'<td class="src">{html.escape(str(log.get("source","")))}</td>'
            f'<td class="txn">{html.escape(str(log.get("transaction_id","")))}</td>'
            f'<td class="msg">{html.escape(str(log.get("message","")))}</td>'
            f'<td class="tags">{tag_str}</td>'
            f'<td class="score">{score}</td>'
            f'</tr>'
        )

    @property
    def extension(self) -> str:
        return "html"


class FormatterContext:
    """Context that uses a strategy. Switch strategy to change output format."""

    _registry: Dict[str, FormatterStrategy] = {
        "dev":      JSONFormatter(),
        "cybersec": CSVFormatter(),
        "sysadmin": HTMLFormatter(),
    }

    @classmethod
    def get(cls, role: str) -> FormatterStrategy:
        return cls._registry.get(role, cls._registry["dev"])

    @classmethod
    def all_roles(cls):
        return list(cls._registry.keys())
