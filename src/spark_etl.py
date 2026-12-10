"""
Distributed PySpark ETL Pipeline:
Parses raw transaction logs, applies schema validation and risk scoring,
writes date-partitioned Parquet to the curated layer, and queries via Spark SQL.
"""
import os
import sys
from pyspark.sql import SparkSession, functions as F


def run_spark_etl(
    input_path: str = "data/raw/big.log",
    output_dir: str = "data/curated/transactions",
):
    spark = (
        SparkSession.builder.appName("fraud-detection-spark-etl")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")

    raw = spark.read.text(input_path)

    # Extract fields matching: TS:<iso> | TXNID:<id> | STATUS:<status> | LATENCY:<ms>ms
    parsed = raw.select(
        F.regexp_extract(F.col("value"), r"TS:([^\s|]+)", 1).alias("ts_str"),
        F.regexp_extract(F.col("value"), r"TXNID:(\d+)", 1).cast("long").alias("txn_id"),
        F.regexp_extract(F.col("value"), r"STATUS:([A-Z_]+)", 1).alias("status"),
        F.regexp_extract(F.col("value"), r"LATENCY:(-?\d+)ms", 1).cast("int").alias("latency_ms"),
    )

    # Filter out malformed rows and negative latencies
    valid = (
        parsed.filter(
            (F.col("txn_id").isNotNull())
            & (F.col("status") != "")
            & (F.col("latency_ms").isNotNull())
            & (F.col("latency_ms") >= 0)
        )
        .withColumn(
            "event_ts",
            F.coalesce(F.to_timestamp("ts_str"), F.current_timestamp()),
        )
        .drop("ts_str")
    )

    # Apply exact domain risk rule
    scored = valid.withColumn(
        "risk_level",
        F.when((F.col("latency_ms") > 180) | (F.col("status") == "REJECTED"), "CRITICAL")
        .otherwise("SAFE"),
    ).withColumn("dt", F.to_date("event_ts"))

    # Write date-partitioned Parquet to curated layer
    (
        scored.write.mode("overwrite")
        .partitionBy("dt")
        .parquet(output_dir)
    )

    # Query curated Parquet layer via Spark SQL
    curated = spark.read.parquet(output_dir)
    curated.createOrReplaceTempView("transactions")

    print("--- Spark SQL Summary on Curated Parquet ---")
    spark.sql(
        """
        SELECT
            dt,
            risk_level,
            COUNT(*) AS txn_count,
            ROUND(AVG(latency_ms), 2) AS avg_latency_ms
        FROM transactions
        GROUP BY dt, risk_level
        ORDER BY dt, risk_level
        """
    ).show(truncate=False)

    spark.stop()


if __name__ == "__main__":
    in_file = sys.argv[1] if len(sys.argv) > 1 else "data/raw/big.log"
    out_folder = sys.argv[2] if len(sys.argv) > 2 else "data/curated/transactions"
    run_spark_etl(in_file, out_folder)