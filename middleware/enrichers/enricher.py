"""
Log Enrichment Handler
Classifies logs by category using keyword rules (no LLM needed).
Adds: category, severity_score, tags, sender_id, enriched_at
"""

import re
import hashlib
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from patterns.chain import LogHandler


# ─── Keyword Rules (order matters: first match wins) ─────────────────────────

CATEGORY_RULES = [
    ("ACCESS_ERROR",       re.compile(r'ACCESS_ERROR|unauthorized|forbidden|401|403', re.I)),
    ("DATETIME_MISMATCH",  re.compile(r'DATETIME_MISMATCH|timestamp.{0,30}differ|time.{0,20}mismatch', re.I)),
    ("TRANSFER",           re.compile(r'TRANSFER_LOG|transfer|IBAN|from\s+IBAN', re.I)),
    ("PAYMENT",            re.compile(r'payment|PAYMENT|card:|kredi\s*kart', re.I)),
    ("TRANSACTION",        re.compile(r'transaction|txnId|TXN-', re.I)),
    ("AUTHENTICATION",     re.compile(r'login|logout|session|auth', re.I)),
    ("SYSTEM_ERROR",       re.compile(r'500|503|internal\s+server|service\s+unavail', re.I)),
    ("BALANCE",            re.compile(r'balance|bakiye|hesap', re.I)),
    ("GENERAL",            re.compile(r'.*')),                # catch-all
]

# Severity scores per level
SEVERITY_MAP = {
    "CRITICAL": 5,
    "ERROR":    4,
    "WARNING":  3,
    "INFO":     2,
    "DEBUG":    1,
}

# Extra tags per category
CATEGORY_TAGS = {
    "ACCESS_ERROR":      ["security", "audit-required"],
    "DATETIME_MISMATCH": ["time-sync-issue", "investigate"],
    "TRANSFER":          ["financial", "high-value"],
    "PAYMENT":           ["financial", "pci-relevant"],
    "TRANSACTION":       ["financial"],
    "AUTHENTICATION":    ["security", "identity"],
    "SYSTEM_ERROR":      ["ops-alert"],
    "BALANCE":           ["financial"],
    "GENERAL":           [],
}


def classify(message: str) -> str:
    for category, pattern in CATEGORY_RULES:
        if pattern.search(message):
            return category
    return "GENERAL"


def generate_sender_id(log: Dict[str, Any]) -> str:
    """Deterministic sender ID from source + session."""
    key = f"{log.get('source','')}{log.get('session_id','')}"
    return "SND-" + hashlib.md5(key.encode()).hexdigest()[:8].upper()


class LogEnricher(LogHandler):
    """
    Chain handler: enriches logs with classification metadata.
    """

    def process(self, log: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        message  = log.get("message", "")
        level    = log.get("level", "INFO").upper()
        category = classify(message)

        log["category"]       = category
        log["severity_score"] = SEVERITY_MAP.get(level, 1)
        log["sender_id"]      = generate_sender_id(log)
        log["enriched_at"]    = datetime.now(timezone.utc).isoformat()

        # Merge tags (existing from anonymizer + category-specific)
        existing_tags = log.get("tags", [])
        cat_tags      = CATEGORY_TAGS.get(category, [])
        log["tags"]   = list(dict.fromkeys(existing_tags + cat_tags))  # dedup, preserve order

        # Remove internal fields
        log.pop("raw", None)

        return log
