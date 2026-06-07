"""
KVKK / GDPR Anonymization Handler
Detects sensitive PII in log messages and masks them.
Sensitive fields: TC Kimlik No, Credit Card, IBAN, Email, Phone
Non-sensitive: city names, generic location — left intact.
"""

import re
from typing import Dict, Any, Optional
from patterns.chain import LogHandler


# ─── Regex Patterns ──────────────────────────────────────────────────────────

# Turkish ID: 11 digits starting with non-zero, after TC: or tckimlik:
_TC_PATTERN    = re.compile(r'(?:TC:|tckimlik:)\s*([1-9]\d{10})', re.IGNORECASE)
_TC_BARE       = re.compile(r'\b([1-9]\d{10})\b')  # bare 11-digit sequences

# Credit card: 13–19 digits, may contain dashes/spaces
_CARD_PATTERN  = re.compile(r'\b(\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{1,7})\b')

# IBAN: TR followed by 24 digits
_IBAN_PATTERN  = re.compile(r'\b(TR\d{24})\b', re.IGNORECASE)

# Email
_EMAIL_PATTERN = re.compile(r'\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b')

# Phone: Turkish mobile patterns
_PHONE_PATTERN = re.compile(r'\b(0?5\d{2}[-\s]?\d{3}[-\s]?\d{4})\b')

# Name patterns after known keywords (simple heuristic)
_NAME_PATTERN  = re.compile(r'(?:by|user|kullanici)\s+([A-ZÇŞĞÜÖİ][a-zçşğüöı]+\s+[A-ZÇŞĞÜÖİ][a-zçşğüöı]+)', re.UNICODE)


def _mask(value: str, keep_last=4) -> str:
    """Replace all but last N chars with *."""
    if len(value) <= keep_last:
        return "****"
    return "*" * (len(value) - keep_last) + value[-keep_last:]


def _mask_email(email: str) -> str:
    parts = email.split("@")
    local = parts[0]
    masked_local = local[0] + "***" if len(local) > 1 else "***"
    return masked_local + "@" + parts[1]


def anonymize_message(message: str) -> tuple[str, bool]:
    """
    Anonymize all KVKK-sensitive fields in a message string.
    Returns (anonymized_message, was_changed).
    """
    original = message
    changed  = False

    # TC Kimlik (with prefix)
    def replace_tc(m):
        nonlocal changed
        changed = True
        return m.group(0).replace(m.group(1), _mask(m.group(1), 3))

    message = _TC_PATTERN.sub(replace_tc, message)

    # Bare TC (11-digit numbers)
    def replace_tc_bare(m):
        nonlocal changed
        changed = True
        return _mask(m.group(1), 3)

    message = _TC_BARE.sub(replace_tc_bare, message)

    # IBAN
    def replace_iban(m):
        nonlocal changed
        changed = True
        return _mask(m.group(1), 6)

    message = _IBAN_PATTERN.sub(replace_iban, message)

    # Credit card
    def replace_card(m):
        nonlocal changed
        changed = True
        card = m.group(1)
        digits_only = re.sub(r'[\s\-]', '', card)
        masked = "*" * (len(digits_only) - 4) + digits_only[-4:]
        # Reformat with dashes every 4
        formatted = "-".join(masked[i:i+4] for i in range(0, len(masked), 4))
        return formatted

    message = _CARD_PATTERN.sub(replace_card, message)

    # Email
    def replace_email(m):
        nonlocal changed
        changed = True
        return _mask_email(m.group(1))

    message = _EMAIL_PATTERN.sub(replace_email, message)

    # Phone
    def replace_phone(m):
        nonlocal changed
        changed = True
        return _mask(re.sub(r'[\s\-]', '', m.group(1)), 4)

    message = _PHONE_PATTERN.sub(replace_phone, message)

    return message, changed


class KVKKAnonymizer(LogHandler):
    """
    Chain handler: anonymizes KVKK-sensitive data in log messages.
    Tags the log with kvkk_anonymized=True if any masking was applied.
    """

    def process(self, log: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        message = log.get("message", "")
        anon_message, changed = anonymize_message(message)
        log["message"] = anon_message
        log["kvkk_anonymized"] = changed
        if changed:
            log.setdefault("tags", []).append("KVKK-MASKED")
        return log
