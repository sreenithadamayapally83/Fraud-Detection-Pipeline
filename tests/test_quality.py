"""
Post-Load Data Quality Checks on the Star-Schema SQLite Warehouse
"""
import sqlite3
from src.pipeline import run_fraud_audit


def q(sql: str, db_path: str = "fraud_audit.db"):
    conn = sqlite3.connect(db_path)
    res = conn.execute(sql).fetchone()[0]
    conn.close()
    return res


def test_warehouse_quality(tmp_path):
    db_file = str(tmp_path / "test_audit.db")
    log_file = tmp_path / "batch.log"
    log_file.write_text(
        "TXNID:101 | STATUS:SUCCESS | LATENCY:45ms\n"
        "TXNID:102 | STATUS:REJECTED | LATENCY:92ms\n"
        "TXNID:103 | STATUS:FAILURE | LATENCY:210ms\n",
        encoding="utf-8",
    )

    run_fraud_audit(log_glob=str(log_file), db_path=db_file, schema_path="sql/schema.sql")

    # 1. No null primary keys
    assert q("SELECT COUNT(*) FROM fact_transactions WHERE event_id IS NULL", db_file) == 0
    # 2. No duplicate event IDs
    assert q("SELECT COUNT(*) - COUNT(DISTINCT event_id) FROM fact_transactions", db_file) == 0
    # 3. Non-negative latency invariant
    assert q("SELECT COUNT(*) FROM fact_transactions WHERE latency_ms < 0", db_file) == 0
    # 4. Foreign-key integrity to dim_status & dim_date
    assert (
        q(
            """SELECT COUNT(*) FROM fact_transactions f
               LEFT JOIN dim_status s ON f.status_key = s.status_key
               WHERE s.status_key IS NULL""",
            db_file,
        )
        == 0
    )
    assert (
        q(
            """SELECT COUNT(*) FROM fact_transactions f
               LEFT JOIN dim_date d ON f.date_key = d.date_key
               WHERE d.date_key IS NULL""",
            db_file,
        )
        == 0
    )
    # 5. Reject rate below 5%
    assert (
        q(
            "SELECT COALESCE(1.0 * SUM(rows_rejected) / NULLIF(SUM(rows_read), 0), 0) FROM pipeline_runs",
            db_file,
        )
        < 0.05
    )