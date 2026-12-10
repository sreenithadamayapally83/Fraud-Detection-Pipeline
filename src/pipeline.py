import glob
import hashlib
import re
import sqlite3
import sys
import uuid
from datetime import datetime, timezone

LATENCY_THRESHOLD_MS = 180
LOG_PATTERN = re.compile(
    r"^(?:TS:(?P<ts>[^\s|]+)\s*\|\s*)?TXNID:(?P<txn_id>\d+)\s*\|\s*STATUS:(?P<status>[A-Z_]+)\s*\|\s*LATENCY:(?P<latency>-?\d+)ms$"
)


def determine_risk(latency_ms: int, status: str) -> str:
    if latency_ms > LATENCY_THRESHOLD_MS or status == "REJECTED":
        return "CRITICAL"
    return "SAFE"


def parse_line(line: str, fallback_ts: str) -> dict:
    match = LOG_PATTERN.match(line.strip())
    if not match:
        raise ValueError("Malformed log format")
    txn_id = int(match.group("txn_id"))
    status = match.group("status")
    latency_ms = int(match.group("latency"))
    if latency_ms < 0:
        raise ValueError(f"Negative latency: {latency_ms}")
    event_ts = match.group("ts") or fallback_ts
    return {
        "txn_id": txn_id,
        "status": status,
        "latency_ms": latency_ms,
        "event_ts": event_ts,
    }


def ensure_dims(conn: sqlite3.Connection, rec: dict) -> tuple[int, int]:
    dt = datetime.fromisoformat(rec["event_ts"].replace("Z", "+00:00"))
    date_key = int(dt.strftime("%Y%m%d"))
    conn.execute(
        "INSERT OR IGNORE INTO dim_date VALUES (?, ?, ?, ?, ?, ?)",
        (date_key, dt.date().isoformat(), dt.year, dt.month, dt.day, dt.weekday()),
    )
    is_error = 1 if rec["status"] in ("REJECTED", "FAILURE") else 0
    conn.execute(
        "INSERT OR IGNORE INTO dim_status(status_name, is_error) VALUES (?, ?)",
        (rec["status"], is_error),
    )
    status_key = conn.execute(
        "SELECT status_key FROM dim_status WHERE status_name = ?",
        (rec["status"],),
    ).fetchone()[0]
    return date_key, status_key


def run_fraud_audit(
    log_glob: str = "data/raw/*.log",
    db_path: str = "fraud_audit.db",
    schema_path: str = "sql/schema.sql",
):
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)

    with open(schema_path, encoding="utf-8") as f:
        conn.executescript(f.read())

    conn.execute(
        "INSERT INTO pipeline_runs(run_id, started_at, status) VALUES (?, ?, ?)",
        (run_id, started_at, "RUNNING"),
    )

    read = loaded = rejected = 0
    status = "SUCCESS"
    files = sorted(glob.glob(log_glob))

    try:
        if not files:
            raise FileNotFoundError(f"No log files matched pattern: {log_glob}")

        for path in files:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    raw = line.strip()
                    if not raw or raw.startswith("Raw_Data,"):
                        continue
                    # Support CSV-wrapped lines if reading legacy fraud_alerts.csv format
                    if ",TXNID:" in raw or (raw.startswith("TXNID:") and "," in raw):
                        raw = raw.split(",", 1)[0].strip()

                    read += 1
                    try:
                        rec = parse_line(raw, fallback_ts=started_at)
                        dk, sk = ensure_dims(conn, rec)
                    except ValueError as e:
                        conn.execute(
                            "INSERT INTO rejected_records(raw_line, reason, load_run_id) VALUES (?, ?, ?)",
                            (raw, str(e), run_id),
                        )
                        rejected += 1
                        continue

                    event_id = hashlib.sha1(raw.encode("utf-8")).hexdigest()
                    risk = determine_risk(rec["latency_ms"], rec["status"])
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO fact_transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            event_id,
                            rec["txn_id"],
                            rec["event_ts"],
                            dk,
                            sk,
                            rec["latency_ms"],
                            risk,
                            run_id,
                        ),
                    )
                    loaded += cur.rowcount

    except Exception:
        status = "FAILED"
        conn.rollback()
        raise
    finally:
        conn.execute(
            """UPDATE pipeline_runs
               SET finished_at=?, rows_read=?, rows_loaded=?, rows_rejected=?, status=?
               WHERE run_id=?""",
            (datetime.now(timezone.utc).isoformat(), read, loaded, rejected, status, run_id),
        )
        conn.commit()
        conn.close()

    print(f"run={run_id} read={read} loaded={loaded} rejected={rejected} status={status}")


if __name__ == "__main__":
    pattern = sys.argv[1] if len(sys.argv) > 1 else "data/raw/*.log"
    run_fraud_audit(pattern)