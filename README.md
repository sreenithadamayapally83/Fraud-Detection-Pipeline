# Fraud Detection & Transaction Anomaly ETL Pipeline

End-to-end batch Data Engineering pipeline that ingests high-volume transaction logs (generated upstream by [`LOG-AGGREGATOR`](https://github.com/sreenithadamayapally83/LOG-AGGREGATOR)), enforces schema contracts, quarantines malformed records, writes date-partitioned Parquet via PySpark, loads an idempotent star-schema SQL warehouse, and serves real-time operational risk analytics in Streamlit.

## Architecture

```mermaid
flowchart LR
    A[Go LOG-AGGREGATOR<br/>Raw Transaction Logs] --> B[Schema Validation &<br/>Regex Parser]
    B -->|Valid Rows| C[PySpark Transform<br/>Risk Scoring]
    B -->|Malformed Rows| D[(rejected_records<br/>Quarantine Table)]
    C --> E[Curated Parquet<br/>Partitioned by dt]
    B -->|SHA-1 Idempotent Load| F[(SQLite Star Schema<br/>fact_transactions)]
    F --> G[Pytest Data Quality<br/>& FK Gates]
    F --> H[Streamlit Ops<br/>Risk Dashboard]
    I[Apache Airflow DAG<br/>Daily Orchestration] -.-> B
```

## Star Schema Data Model (`sql/schema.sql`)

```mermaid
erDiagram
    fact_transactions ||--|| dim_date : "date_key"
    fact_transactions ||--|| dim_status : "status_key"
    fact_transactions ||--|| pipeline_runs : "load_run_id"

    fact_transactions {
        text event_id PK "SHA-1 of raw line (idempotency key)"
        int txn_id
        text event_ts
        int date_key FK
        int status_key FK
        int latency_ms
        text risk_level "SAFE | CRITICAL"
        text load_run_id FK
    }
    dim_date {
        int date_key PK
        text full_date
        int year
        int month
        int day
        int weekday
    }
    dim_status {
        int status_key PK
        text status_name
        int is_error
    }
    pipeline_runs {
        text run_id PK
        text started_at
        text finished_at
        int rows_read
        int rows_loaded
        int rows_rejected
        text status
    }
    rejected_records {
        int reject_id PK
        text raw_line
        text reason
        text load_run_id FK
    }
```

## Benchmark Results (1,000,000 Transaction Logs)

Benchmarked locally on 1,000,000 synthetic transaction records (`scripts/make_logs.py`):

| Engine / Layer | Output Format | Runtime (1M Rows) | Throughput | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Python + SQLite ETL** (`src/pipeline.py`) | Star-Schema SQL Warehouse | **91.63 s** | ~10,913 rows/s | SHA-1 deduplication, FK dimension lookups, audit logging |
| **PySpark ETL** (`src/spark_etl.py`) | Date-Partitioned Parquet (`dt=YYYY-MM-DD`) | **11.28 s** | ~88,615 rows/s | **8.1x speedup**; Spark SQL analytical aggregations |

## Data Quality & Reliability Guarantees

* **Idempotent Incremental Loads:** Every valid log line is hashed (`SHA-1`) into `event_id` and inserted via `INSERT OR IGNORE`, ensuring safe re-runs with zero duplicate facts.
* **Dead-Letter Quarantine:** Malformed records or negative latencies are caught, logged with failure reasons in `rejected_records`, and tracked in `pipeline_runs` without crashing batch execution.
* **Automated Quality Gates (`tests/test_quality.py`):** Enforces zero null primary keys, zero duplicate `event_id`s, non-negative latency invariants, referential integrity across `dim_date` and `dim_status`, and a `< 5%` reject-rate threshold via GitHub Actions CI.

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Generate 1M benchmark logs & run idempotent SQL warehouse load
python scripts/make_logs.py
python src/pipeline.py data/raw/big.log

# 3. Run PySpark partitioned Parquet ETL + Spark SQL summary
python src/spark_etl.py data/raw/big.log data/curated/transactions

# 4. Run unit & data-quality test suite
pytest -v

# 5. Launch Ops Dashboard
streamlit run src/app.py
```

## Project Structure

```text
├── .github/workflows/ci.yml   # Automated pytest + Spark + idempotency CI
├── dags/fraud_etl_dag.py      # Daily Apache Airflow orchestration DAG
├── scripts/make_logs.py       # 1,000,000-row benchmark log generator
├── sql/schema.sql             # Star-schema & audit DDL
├── src/
│   ├── pipeline.py            # Idempotent Python/SQLite warehouse loader
│   ├── spark_etl.py           # PySpark partitioned Parquet & Spark SQL job
│   └── app.py                 # Streamlit operational risk dashboard
├── tests/
│   ├── fixtures/ci_sample.log # Deterministic sample fixture for CI
│   ├── test_pipeline.py       # Parser & risk-scoring unit tests
│   └── test_quality.py        # Post-load SQL warehouse data-quality checks
├── Dockerfile
└── requirements.txt
```