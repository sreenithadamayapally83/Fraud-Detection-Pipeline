CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    rows_read INTEGER DEFAULT 0,
    rows_loaded INTEGER DEFAULT 0,
    rows_rejected INTEGER DEFAULT 0,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    weekday INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_status (
    status_key INTEGER PRIMARY KEY AUTOINCREMENT,
    status_name TEXT UNIQUE NOT NULL,
    is_error INTEGER NOT NULL CHECK (is_error IN (0, 1))
);

CREATE TABLE IF NOT EXISTS fact_transactions (
    event_id TEXT PRIMARY KEY,          -- SHA-1 of raw line => idempotent loads
    txn_id INTEGER NOT NULL,
    event_ts TEXT NOT NULL,
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    status_key INTEGER NOT NULL REFERENCES dim_status(status_key),
    latency_ms INTEGER NOT NULL CHECK (latency_ms >= 0),
    risk_level TEXT NOT NULL CHECK (risk_level IN ('SAFE', 'CRITICAL')),
    load_run_id TEXT NOT NULL REFERENCES pipeline_runs(run_id)
);

CREATE TABLE IF NOT EXISTS rejected_records (
    reject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_line TEXT,
    reason TEXT,
    load_run_id TEXT REFERENCES pipeline_runs(run_id)
);

CREATE INDEX IF NOT EXISTS ix_fact_date ON fact_transactions(date_key);
CREATE INDEX IF NOT EXISTS ix_fact_risk ON fact_transactions(risk_level);
CREATE INDEX IF NOT EXISTS ix_fact_txn ON fact_transactions(txn_id);