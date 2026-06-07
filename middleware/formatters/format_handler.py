"""
Format Handler - wraps the Strategy pattern into the Chain.
Produces formatted output per consumer role using the selected FormatterStrategy.
Also adds CSV header line on first call.
"""

import threading
from typing import Dict, Any, Optional
from patterns.chain import LogHandler
from patterns.strategy import FormatterContext, CSVFormatter


class FormatHandler(LogHandler):
    """Chain handler: formats the enriched+anonymized log for a specific role."""

    _csv_header_written = threading.local()

    def __init__(self, role: str):
        super().__init__()
        self.role      = role
        self.formatter = FormatterContext.get(role)

    def process(self, log: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        # Attach formatted output; the writer will use log["_formatted"]
        if isinstance(self.formatter, CSVFormatter):
            formatted = self._csv_with_header(log)
        else:
            formatted = self.formatter.format(log)

        log["_formatted"]  = formatted
        log["_format_ext"] = self.formatter.extension
        log["_role"]       = self.role
        return log

    def _csv_with_header(self, log: Dict[str, Any]) -> str:
        import csv, io
        formatter = self.formatter
        key = f"header_written_{self.role}"
        if not getattr(self._csv_header_written, key, False):
            setattr(self._csv_header_written, key, True)
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=formatter.FIELDS,
                                    extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            header = buf.getvalue().rstrip()
            return header + "\n" + formatter.format(log)
        return formatter.format(log)
