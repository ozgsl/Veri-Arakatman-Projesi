"""
Middleware Server
- Listens for TCP log stream from producer
- Runs each log through the Chain of Responsibility pipeline
- Uses Strategy pattern for per-role formatting
- Notifies Observers (metrics + dropped-log recorder)
- Writes processed logs to /output/{role}.{ext}
- Exposes /metrics and /dropped endpoints via simple HTTP server
"""

import sys
import os
sys.path.insert(0, "/app")
sys.path.insert(0, "/app/patterns")
sys.path.insert(0, "/app/filters")
sys.path.insert(0, "/app/enrichers")
sys.path.insert(0, "/app/formatters")

import json
import socket
import threading
import time
import logging
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Dict, Any

from patterns.chain   import LogHandler
from patterns.observer import EventBus, MetricsObserver, DroppedLogObserver, PipelineEvent
from filters.performance import PerformanceFilter
from filters.anonymizer  import KVKKAnonymizer
from enrichers.enricher  import LogEnricher
from formatters.format_handler import FormatHandler
from patterns.strategy import FormatterContext

logging.basicConfig(level=logging.INFO, format='%(asctime)s [MIDDLEWARE] %(message)s')
logger = logging.getLogger(__name__)

OUTPUT_DIR = "/output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ─── Global Observers ────────────────────────────────────────────────────────
bus          = EventBus()
metrics_obs  = MetricsObserver()
dropped_obs  = DroppedLogObserver(max_size=500)
bus.subscribe(metrics_obs)
bus.subscribe(dropped_obs)

# ─── Role Output Writers ──────────────────────────────────────────────────────
_output_locks: Dict[str, threading.Lock] = {}
_html_header_written: Dict[str, bool]    = {}

def get_lock(role: str) -> threading.Lock:
    if role not in _output_locks:
        _output_locks[role] = threading.Lock()
    return _output_locks[role]

def write_output(log: Dict[str, Any]):
    role      = log.get("_role", "dev")
    ext       = log.get("_format_ext", "json")
    formatted = log.get("_formatted", "")
    path      = os.path.join(OUTPUT_DIR, f"{role}.{ext}")

    with get_lock(role):
        if ext == "html" and not _html_header_written.get(role):
            _html_header_written[role] = True
            with open(path, "w", encoding="utf-8") as f:
                f.write(HTML_PAGE_HEADER)
        with open(path, "a", encoding="utf-8") as f:
            if ext == "json":
                f.write(formatted + "\n")
            elif ext == "html":
                f.write(formatted + "\n")
            else:
                f.write(formatted + "\n")

HTML_PAGE_HEADER = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<title>Middleware Log Dashboard</title>
<style>
body{font-family:monospace;background:#1a1a2e;color:#e0e0e0;margin:0;padding:10px}
table{width:100%;border-collapse:collapse;font-size:12px}
th{background:#16213e;color:#0f3460;padding:6px 8px;text-align:left;position:sticky;top:0}
td{padding:4px 8px;border-bottom:1px solid #222}
tr:hover{background:#16213e}
.tag{background:#0f3460;color:#e94560;padding:2px 5px;border-radius:3px;margin:1px;font-size:10px}
.level-critical td{border-left:3px solid #ff4444}
.level-error    td{border-left:3px solid #ff8800}
.level-warning  td{border-left:3px solid #ffcc00}
</style>
</head>
<body>
<h2 style="color:#e94560">🛡️ Middleware Log Dashboard — SysAdmin View</h2>
<table>
<thead><tr>
<th>Timestamp</th><th>Level</th><th>Category</th><th>Source</th>
<th>Txn ID</th><th>Message</th><th>Tags</th><th>Score</th>
</tr></thead>
<tbody>
"""

# ─── Build Pipeline ──────────────────────────────────────────────────────────

def build_pipeline(role: str) -> LogHandler:
    """
    Chain: PerformanceFilter → KVKKAnonymizer → LogEnricher → FormatHandler
    The _drop_reason trick: PerformanceFilter sets it before returning None,
    but the chain already can't call next. We handle drops in the server loop.
    """
    perf    = PerformanceFilter()
    anon    = KVKKAnonymizer()
    enrich  = LogEnricher()
    fmt     = FormatHandler(role)

    perf.set_next(anon).set_next(enrich).set_next(fmt)
    return perf


PIPELINES = {role: build_pipeline(role) for role in FormatterContext.all_roles()}


# ─── HTTP Metrics Server ──────────────────────────────────────────────────────

class MetricsHandler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass  # silence HTTP access logs

    def do_GET(self):
        if self.path == "/metrics":
            data = metrics_obs.snapshot()
            body = json.dumps(data, indent=2).encode()
            self._respond(200, "application/json", body)
        elif self.path == "/dropped":
            data = dropped_obs.recent(50)
            body = json.dumps(data, indent=2).encode()
            self._respond(200, "application/json", body)
        elif self.path == "/health":
            self._respond(200, "text/plain", b"OK")
        else:
            self._respond(404, "text/plain", b"Not found")

    def _respond(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)


def start_metrics_server(port=8080):
    server = HTTPServer(("0.0.0.0", port), MetricsHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    logger.info(f"Metrics server on :{port}  /metrics  /dropped  /health")


# ─── Log Processing ───────────────────────────────────────────────────────────

def process_log(raw: Dict[str, Any]):
    bus.publish(PipelineEvent.RECEIVED, raw)

    # We need to run the log through all role pipelines.
    # Clone it for each role to avoid mutation side-effects.
    import copy

    all_dropped = True

    for role, pipeline in PIPELINES.items():
        log_copy = copy.deepcopy(raw)
        result   = pipeline(log_copy)

        if result is None:
            # Log was dropped. The pipeline mutated log_copy with _drop_reason.
            # Publish drop event once (first role is enough).
            if all_dropped:
                raw["_drop_reason"] = log_copy.get("_drop_reason", "filtered")
            # all roles drop the same log (performance filter is role-agnostic)
        else:
            all_dropped = False
            write_output(result)
            bus.publish(PipelineEvent.PROCESSED, result)

    if all_dropped:
        bus.publish(PipelineEvent.DROPPED, raw)


# ─── TCP Server ───────────────────────────────────────────────────────────────

def handle_client(conn: socket.socket, addr):
    logger.info(f"Producer connected from {addr}")
    f = conn.makefile("r")
    try:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                log = json.loads(line)
                process_log(log)
            except json.JSONDecodeError as e:
                logger.warning(f"Bad JSON: {e}")
    except Exception as e:
        logger.warning(f"Client error: {e}")
    finally:
        logger.info(f"Producer disconnected from {addr}")
        conn.close()


def start_tcp_server(port=9000):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(5)
    logger.info(f"TCP log listener on :{port}")
    while True:
        conn, addr = srv.accept()
        t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
        t.start()


# ─── Stats Printer ────────────────────────────────────────────────────────────

def stats_printer():
    while True:
        time.sleep(10)
        snap = metrics_obs.snapshot()
        logger.info(
            f"STATS | received={snap['received']} processed={snap['processed']} "
            f"dropped={snap['dropped']} ({snap['drop_rate_pct']}%) "
            f"TPS={snap['throughput_tps']} uptime={snap['uptime_sec']}s"
        )


if __name__ == "__main__":
    start_metrics_server(8080)
    threading.Thread(target=stats_printer, daemon=True).start()
    start_tcp_server(9000)
