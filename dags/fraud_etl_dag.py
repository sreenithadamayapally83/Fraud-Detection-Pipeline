"""
Apache Airflow DAG for Daily Fraud Detection ETL Pipeline
Orchestrates log verification -> Spark Parquet transformation -> SQLite star-schema load -> data quality gates.
"""
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    "owner": "sreenitha",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="fraud_detection_daily_etl",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    default_args=default_args,
    tags=["etl", "fraud-detection", "spark", "warehouse"],
) as dag:
    extract = BashOperator(
        task_id="verify_raw_logs",
        bash_command="ls -lh /opt/project/data/raw/*.log",
    )

    spark_transform = BashOperator(
        task_id="spark_parquet_transform",
        bash_command="python /opt/project/src/spark_etl.py /opt/project/data/raw/*.log /opt/project/data/curated/transactions",
    )

    load_warehouse = BashOperator(
        task_id="load_star_schema_warehouse",
        bash_command="python /opt/project/src/pipeline.py /opt/project/data/raw/*.log",
    )

    quality_checks = BashOperator(
        task_id="run_data_quality_gates",
        bash_command="pytest -q /opt/project/tests/test_quality.py /opt/project/tests/test_pipeline.py",
    )

    extract >> spark_transform >> load_warehouse >> quality_checks