"""
Generates 1,000,000 synthetic transaction logs matching the Go log-aggregator format
with ISO timestamps so both Python/SQLite and PySpark partitioned ETL can benchmark throughput.
"""
import datetime as dt
import os
import random

os.makedirs("data/raw", exist_ok=True)
t0 = dt.datetime(2026, 12, 10, 0, 0, 0, tzinfo=dt.timezone.utc)
statuses = ["SUCCESS", "SUCCESS", "SUCCESS", "SUCCESS", "FAILURE", "REJECTED"]

out_path = "data/raw/big.log"
with open(out_path, "w", encoding="utf-8") as f:
    for i in range(1, 1_000_001):
        ts = (t0 + dt.timedelta(seconds=i // 15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        status = random.choice(statuses)
        latency = int(random.expovariate(1 / 120))
        f.write(f"TS:{ts} | TXNID:{i} | STATUS:{status} | LATENCY:{latency}ms\n")

print(f"Generated 1,000,000 rows in {out_path}")