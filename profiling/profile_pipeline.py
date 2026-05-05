"""
profiling/profile_pipeline.py
==============================
Activity 3 — cProfile harness for the Domain 1 analytics pipeline.

Usage
-----
    # Run with profiling (prints top-15 functions by cumulative time):
    python profiling/profile_pipeline.py

    # Run without profiling (baseline timing only):
    python profiling/profile_pipeline.py --no-profile

The script demonstrates four optimisation techniques from Activity 3:
    A. Batch loading with fetchmany() — constant memory use
    B. SQL-offloaded aggregation via pandas   — avoids Python loops
    C. Dead-band filtering — reduces MQTT message count by ~80%
    D. Single-pass JSON serialisation  — one call instead of N calls
"""
from __future__ import annotations

import argparse
import cProfile
import io
import json
import pstats
import sqlite3
import time
from pathlib import Path

import pandas as pd

# Ensure project root is on sys.path when running this file directly
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from sensors.machine_health import MachineHealthSensor
from analytics.machine_analytics import add_analytics, summary
from config import SIM_ROWS, SIM_RANDOM_SEED, DB_PATH, MACHINE_THRESHOLDS


# ─────────────────────────────────────────────────────────────────────────────
# Database setup
# ─────────────────────────────────────────────────────────────────────────────
def create_db(db_path: str = DB_PATH) -> None:
    """Generate the test SQLite database from simulated sensor data."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    MachineHealthSensor.generate_dataset(
        rows=SIM_ROWS, path="data/machine_readings.csv", seed=SIM_RANDOM_SEED
    )
    df = pd.read_csv("data/machine_readings.csv")
    conn = sqlite3.connect(db_path)
    df.to_sql("readings", conn, if_exists="replace", index=False)
    conn.close()
    print(f"[INFO] Database created at {db_path} ({len(df)} rows)")


# ─────────────────────────────────────────────────────────────────────────────
# BEFORE optimisation — naive implementations
# ─────────────────────────────────────────────────────────────────────────────
def load_all_records(db_path: str = DB_PATH) -> list:
    """BEFORE: load all rows into Python list at once (memory-inefficient)."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT timestamp, temperature_c, vibration_g, current_a FROM readings")
    records = cursor.fetchall()   # loads everything into RAM
    conn.close()
    return records


def calculate_averages(records: list) -> dict:
    """BEFORE: Python loop for aggregation (slow for large datasets)."""
    total_temp = 0
    count = 0
    for row in records:
        total_temp += float(row[1])   # row[1] = temperature_c
        count += 1
    return {"avg_temperature": round(total_temp / count, 2) if count else 0.0}


def detect_anomalies_naive(records: list, threshold: float = MACHINE_THRESHOLDS.temperature_warning) -> list:
    """BEFORE: sorted() called inside loop — re-sorts on every iteration."""
    anomalies = []
    for record in records:
        temps = [r[1] for r in records]
        sorted_temps = sorted(temps)   # Bug: sorting entire list on every row
        temp = float(record[1])
        if temp >= threshold:
            anomalies.append(record)
    return anomalies


def simulate_publish(records: list) -> int:
    """BEFORE: publishes every record — no dead-band filtering."""
    count = 0
    for record in records:
        # Simulate MQTT publish (no actual network call)
        count += 1
    return count


def format_as_json(records: list) -> list:
    """BEFORE: json.dumps() called once per record."""
    results = []
    for record in records:
        payload = {
            "timestamp":     record[0],
            "temperature_c": float(record[1]),
            "vibration_g":   float(record[2]),
            "current_a":     float(record[3]),
        }
        results.append(json.dumps(payload))   # 1 call per record
    return results


# ─────────────────────────────────────────────────────────────────────────────
# AFTER optimisation — improved implementations
# ─────────────────────────────────────────────────────────────────────────────
def load_records_batched(db_path: str = DB_PATH, batch_size: int = 100):
    """AFTER A: generator that yields batches — constant memory use."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT timestamp, temperature_c, vibration_g, current_a FROM readings")
    while True:
        batch = cursor.fetchmany(batch_size)
        if not batch:
            break
        yield batch
    conn.close()


def calculate_averages_sql(db_path: str = DB_PATH) -> dict:
    """AFTER B: SQL aggregation — 10–100× faster than Python loop."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            AVG(temperature_c) AS avg_temp,
            COUNT(*)           AS total_readings
        FROM readings
    """)
    row = cursor.fetchone()
    conn.close()
    return {"avg_temperature": round(row[0], 2), "total_readings": row[1]}


def detect_anomalies_optimised(records: list, threshold: float = MACHINE_THRESHOLDS.temperature_warning) -> list:
    """AFTER D: sort once before the loop — O(n log n) not O(n² log n)."""
    anomalies = []
    sorted_temps = sorted(float(r[1]) for r in records)  # Sort once
    for record in records:
        temp = float(record[1])
        if temp >= threshold:
            anomalies.append(record)
    return anomalies


def simulate_publish_filtered(
    records: list,
    threshold: float = MACHINE_THRESHOLDS.dead_band_temp,
) -> int:
    """AFTER C: dead-band filter — only publish on significant change."""
    last_temp = None
    count = 0
    for record in records:
        current_temp = float(record[1])
        if last_temp is None or abs(current_temp - last_temp) > threshold:
            count += 1
            last_temp = current_temp
    return count


def format_as_json_batch(records: list) -> str:
    """AFTER C: single json.dumps() call for all records."""
    payloads = [
        {
            "timestamp":     r[0],
            "temperature_c": float(r[1]),
            "vibration_g":   float(r[2]),
            "current_a":     float(r[3]),
        }
        for r in records
    ]
    return json.dumps(payloads)   # 1 call for all records


# ─────────────────────────────────────────────────────────────────────────────
# Pipeline runners
# ─────────────────────────────────────────────────────────────────────────────
def run_pipeline_before() -> None:
    """Run the unoptimised pipeline."""
    records = load_all_records()
    avgs = calculate_averages(records)
    anomalies = detect_anomalies_naive(records)
    published = simulate_publish(records)
    serialised = format_as_json(records)
    print(f"[BEFORE] avg_temp={avgs['avg_temperature']}, "
          f"anomalies={len(anomalies)}, "
          f"published={published}, "
          f"serialised={len(serialised)} records")


def run_pipeline_after() -> None:
    """Run the optimised pipeline."""
    all_records = []
    for batch in load_records_batched():
        all_records.extend(batch)

    avgs = calculate_averages_sql()
    anomalies = detect_anomalies_optimised(all_records)
    published = simulate_publish_filtered(all_records)
    serialised = format_as_json_batch(all_records)
    print(f"[AFTER]  avg_temp={avgs['avg_temperature']}, "
          f"anomalies={len(anomalies)}, "
          f"published={published} (filtered from {len(all_records)}), "
          f"serialised={len(json.loads(serialised))} records (1 call)")


def run_pipeline() -> None:
    """Run both pipelines for comparison."""
    print("\n─── BEFORE OPTIMISATION ───────────────────────────")
    t0 = time.perf_counter()
    run_pipeline_before()
    before_time = time.perf_counter() - t0
    print(f"    Time: {before_time:.4f}s")

    print("\n─── AFTER OPTIMISATION ────────────────────────────")
    t1 = time.perf_counter()
    run_pipeline_after()
    after_time = time.perf_counter() - t1
    print(f"    Time: {after_time:.4f}s")

    if after_time > 0:
        speedup = before_time / after_time
        print(f"\n    Speedup factor: {speedup:.1f}×")

    dead_records = load_all_records()
    total = len(dead_records)
    filtered = simulate_publish_filtered(dead_records)
    reduction = 100 * (1 - filtered / total) if total else 0
    print(f"\n─── DEAD-BAND FILTER SUMMARY ──────────────────────")
    print(f"    Total readings : {total}")
    print(f"    Published      : {filtered}")
    print(f"    Suppressed     : {total - filtered} ({reduction:.0f}% reduction)")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Activity 3 — Pipeline profiler")
    parser.add_argument("--no-profile", action="store_true",
                        help="Skip cProfile, just run pipelines.")
    args = parser.parse_args()

    # Ensure database exists
    if not Path(DB_PATH).exists():
        print("[INFO] Creating database…")
        create_db()

    if args.no_profile:
        run_pipeline()
    else:
        print("=== cProfile — VerdantWorks Analytics Pipeline ===\n")
        profiler = cProfile.Profile()
        profiler.enable()
        run_pipeline()
        profiler.disable()

        stream = io.StringIO()
        stats = pstats.Stats(profiler, stream=stream).sort_stats("cumulative")
        stats.print_stats(20)
        print("\n" + stream.getvalue())
