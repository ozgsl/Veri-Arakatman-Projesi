"""
Log Producer - Simulates a financial institution's transaction system.
Generates realistic log data including sensitive info (KVKK-relevant) and sends to middleware.
"""

import random
import time
import socket
import json
import logging
import string
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO, format='%(asctime)s [PRODUCER] %(message)s')
logger = logging.getLogger(__name__)

# ─── Fake Data Pools ─────────────────────────────────────────────────────────

FIRST_NAMES = ["Ali", "Ayşe", "Mehmet", "Fatma", "Ahmet", "Zeynep", "Mustafa", "Elif", "Hüseyin", "Hatice"]
LAST_NAMES  = ["Yılmaz", "Kaya", "Demir", "Şahin", "Çelik", "Yıldız", "Güneş", "Arslan", "Koç", "Kurt"]
CITIES      = ["İstanbul", "Ankara", "İzmir", "Bursa", "Antalya", "Adana", "Konya", "Mersin"]
IPS         = [f"192.168.{random.randint(1,10)}.{random.randint(1,254)}" for _ in range(20)]
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15",
    "PostmanRuntime/7.29.0",
    "python-requests/2.28.0",
]
ENDPOINTS   = ["/api/transfer", "/api/login", "/api/balance", "/api/payment", "/api/withdraw", "/api/history"]
ERROR_CODES = [200, 200, 200, 200, 200, 400, 401, 403, 404, 500, 503]
LOG_LEVELS  = ["INFO", "INFO", "INFO", "WARNING", "WARNING", "ERROR", "ERROR", "CRITICAL", "DEBUG"]

TRANSACTION_TYPES = ["TRANSFER", "PAYMENT", "WITHDRAWAL", "DEPOSIT", "REFUND"]
CURRENCIES        = ["TRY", "USD", "EUR"]
BANKS             = ["Ziraat", "İş Bankası", "Garanti", "Akbank", "Yapı Kredi", "Halkbank"]

def rand_tc():
    """Generate a fake Turkish ID number"""
    digits = [random.randint(0, 9) for _ in range(10)]
    digits[0] = random.randint(1, 9)
    return "".join(map(str, digits)) + str(
        (sum(digits[:9:2]) * 7 - sum(digits[1:9:2])) % 10
    )

def rand_card():
    prefix = random.choice(["4111", "5500", "3714", "6011"])
    middle = "".join([str(random.randint(0,9)) for _ in range(8)])
    last4  = "".join([str(random.randint(0,9)) for _ in range(4)])
    return f"{prefix}{middle[:4]}-{middle[4:]}-{last4}"

def rand_iban():
    return f"TR{random.randint(10,99)}{''.join([str(random.randint(0,9)) for _ in range(24)])}"

def rand_email(fname, lname):
    domains = ["gmail.com", "hotmail.com", "yahoo.com", "outlook.com", "financemail.tr"]
    return f"{fname.lower()}.{lname.lower()}{random.randint(1,99)}@{random.choice(domains)}"

def rand_phone():
    return f"05{random.randint(30,59)}{random.randint(1000000,9999999)}"

def rand_txn_id():
    return "TXN-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=12))

def rand_session_id():
    return "SES-" + "".join(random.choices(string.hexdigits[:16], k=16)).upper()

def generate_log():
    level    = random.choice(LOG_LEVELS)
    ts       = datetime.utcnow().isoformat() + "Z"
    fname    = random.choice(FIRST_NAMES)
    lname    = random.choice(LAST_NAMES)
    city     = random.choice(CITIES)
    ip       = random.choice(IPS)
    endpoint = random.choice(ENDPOINTS)
    status   = random.choice(ERROR_CODES)
    txn_type = random.choice(TRANSACTION_TYPES)
    txn_id   = rand_txn_id()
    session  = rand_session_id()
    amount   = round(random.uniform(10, 50000), 2)
    currency = random.choice(CURRENCIES)
    bank     = random.choice(BANKS)
    ua       = random.choice(USER_AGENTS)

    # Build message based on log level / scenario
    scenario = random.random()

    if scenario < 0.25:
        # Sensitive transaction log
        tc = rand_tc()
        card = rand_card()
        email = rand_email(fname, lname)
        phone = rand_phone()
        message = (
            f"Transaction initiated by {fname} {lname} (TC:{tc}) "
            f"email:{email} phone:{phone} "
            f"card:{card} amount:{amount} {currency} "
            f"via {bank} | endpoint:{endpoint} | txnId:{txn_id}"
        )
    elif scenario < 0.45:
        # Access error
        message = (
            f"ACCESS_ERROR: Unauthorized access attempt on {endpoint} "
            f"from IP {ip} | session:{session} | status:{status} | ua:{ua}"
        )
        level = random.choice(["ERROR", "CRITICAL", "WARNING"])
    elif scenario < 0.60:
        # Datetime mismatch
        bad_ts = (datetime.utcnow() - timedelta(hours=random.randint(1, 48))).isoformat()
        message = (
            f"DATETIME_MISMATCH: Request timestamp {bad_ts} differs from server time {ts} "
            f"| session:{session} | txnId:{txn_id} | endpoint:{endpoint}"
        )
        level = random.choice(["WARNING", "ERROR"])
    elif scenario < 0.72:
        # IBAN/transfer with PII
        iban_src = rand_iban()
        iban_dst = rand_iban()
        email    = rand_email(fname, lname)
        message  = (
            f"TRANSFER_LOG: {fname} {lname} email:{email} "
            f"from IBAN:{iban_src} to IBAN:{iban_dst} "
            f"amount:{amount} {currency} | txnId:{txn_id} | city:{city}"
        )
    elif scenario < 0.82:
        # Docker/system noise
        level   = random.choice(["INFO", "DEBUG", "WARNING"])
        message = random.choice([
            f"Container health check OK | uptime:{random.randint(100,9999)}s",
            f"GC pause {random.randint(1,200)}ms | heap:{random.randint(100,800)}MB",
            f"Connection pool size: {random.randint(5,50)} | idle: {random.randint(1,10)}",
            f"Scheduled job heartbeat | job:cleanup | status:running",
            f"Config reload triggered | env:production",
        ])
    else:
        # Generic info
        message = (
            f"Request {txn_type} completed | endpoint:{endpoint} "
            f"status:{status} | latency:{random.randint(5,2000)}ms "
            f"| city:{city} | txnId:{txn_id}"
        )

    return {
        "timestamp": ts,
        "level": level,
        "source": "finance-core",
        "session_id": session,
        "transaction_id": txn_id,
        "ip": ip,
        "message": message,
        "raw": True,
    }


def connect_to_middleware(host, port, retries=10):
    for i in range(retries):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((host, port))
            logger.info(f"Connected to middleware at {host}:{port}")
            return s
        except ConnectionRefusedError:
            logger.warning(f"Middleware not ready, retry {i+1}/{retries}...")
            time.sleep(3)
    raise RuntimeError("Could not connect to middleware after retries")


def run():
    host = "middleware"
    port = 9000
    batch_size = int(__import__("os").environ.get("BATCH_SIZE", "1"))
    delay      = float(__import__("os").environ.get("DELAY_MS", "50")) / 1000

    sock = connect_to_middleware(host, port)
    f    = sock.makefile("w")

    sent = 0
    logger.info("Starting log production...")

    while True:
        try:
            logs = [generate_log() for _ in range(batch_size)]
            for log in logs:
                line = json.dumps(log) + "\n"
                f.write(line)
            f.flush()
            sent += len(logs)
            if sent % 500 == 0:
                logger.info(f"Sent {sent} logs total")
            time.sleep(delay)
        except (BrokenPipeError, OSError):
            logger.warning("Connection lost. Reconnecting...")
            time.sleep(2)
            sock = connect_to_middleware(host, port)
            f    = sock.makefile("w")


if __name__ == "__main__":
    run()
