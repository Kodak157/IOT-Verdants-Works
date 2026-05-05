"""
main.py
========
VerdantWorks IoT System — Entry Point (Activity 1 integration contract)

This file connects the three modules together and is the ONLY file that
knows about all three layers:
    sensors/        — reads sensor data
    communication/  — publishes over MQTT
    dashboard/      — (launched separately via streamlit run dashboard/app.py)

It does NOT contain any sensor physics, MQTT protocol logic, or display code.
That separation is the key design principle from Activity 1.

Usage
-----
    # Generate dataset and run analytics only (no MQTT required):
    python main.py --offline

    # Live simulation with MQTT publishing:
    python main.py

    # Specify number of readings:
    python main.py --rows 100
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd

# ── Logging configuration (Activity 2 — Task 1) ──────────────────────────────
# Configured ONCE here at the entry point. All sub-modules use
# logging.getLogger(__name__) and inherit this configuration automatically.
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)-8s] %(module)-22s: %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("outputs/verdantworks.log", mode="a", encoding="utf-8"),
    ],
)
logger = logging.getLogger("verdantworks.main")

# ── Module imports (Activity 1 — correct import paths) ───────────────────────
# Imports use the full package path relative to the project root.
# Running as: python main.py (from IOT-Verdants-Works/)
from sensors.machine_health import MachineHealthSensor
from communication.mqtt_handler import MQTTHandler
from analytics.machine_analytics import add_analytics, classify_row, summary
from config import (
    MACHINES,
    MQTT_TOPICS,
    SIM_INTERVAL_S,
    SIM_RANDOM_SEED,
    SIM_ROWS,
    MACHINE_DATA_PATH,
    MACHINE_SUMMARY_PATH,
    OUTPUT_DIR,
)


# ─────────────────────────────────────────────────────────────────────────────
# Offline mode — generate dataset and run analytics without MQTT
# ─────────────────────────────────────────────────────────────────────────────
def run_offline(rows: int = SIM_ROWS) -> None:
    """
    Generate the machine-health dataset, run analytics, and write outputs.

    This mode requires no network connection. It produces the data files
    needed by the Streamlit dashboard and the report visualisations.
    """
    logger.info("=== VerdantWorks IoT — Offline Mode (Domain 1: Machine Health) ===")

    # Step 1: Generate reproducible dataset
    logger.info("Generating dataset: %d readings per machine × %d machines…",
                rows, len(MACHINES))
    csv_path = MachineHealthSensor.generate_dataset(rows=rows, seed=SIM_RANDOM_SEED)
    logger.info("Dataset written: %s", csv_path)

    # Step 2: Load and validate
    df = pd.read_csv(csv_path)
    logger.debug(
        "Dataset loaded — shape=%s, columns=%s",
        df.shape, df.columns.tolist(),
    )

    # Activity 1 — Task 2 (Bug A): verify types at module boundary
    sample = df.iloc[0]
    logger.debug(
        "[DEBUG] Type check: temperature_c=%s (%s), timestamp=%s",
        sample["temperature_c"], type(sample["temperature_c"]).__name__,
        sample["timestamp"],
    )

    # Step 3: Run analytics
    logger.info("Running cloud analytics pipeline…")
    analysed = add_analytics(df)

    # Step 4: Write analysed CSV
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    analysed_path = "outputs/machine_analysed.csv"
    analysed.to_csv(analysed_path, index=False)
    logger.info("Analysed data written: %s", analysed_path)

    # Step 5: Write summary JSON
    kpis = summary(df)
    Path(MACHINE_SUMMARY_PATH).parent.mkdir(parents=True, exist_ok=True)
    with open(MACHINE_SUMMARY_PATH, "w") as fh:
        json.dump(kpis, fh, indent=2)
    logger.info("KPI summary written: %s", MACHINE_SUMMARY_PATH)

    # Step 6: Generate visualisation plots
    _generate_plots(analysed)

    # Final summary to console
    logger.info("─── Summary ───────────────────────────────────────")
    logger.info("Total readings  : %d", kpis["total_readings"])
    logger.info("CRITICAL events : %d", kpis["critical_events"])
    logger.info("WARNING events  : %d", kpis["warning_events"])
    logger.info("Max temperature : %.1f °C", kpis["max_temperature_c"])
    logger.info("Max vibration   : %.3f g", kpis["max_vibration_g"])
    logger.info("Mean risk score : %.1f / 100", kpis["mean_risk_score"])
    logger.info("───────────────────────────────────────────────────")
    logger.info("Run dashboard:  streamlit run dashboard/app.py")


# ─────────────────────────────────────────────────────────────────────────────
# Live mode — sensor → MQTT loop
# ─────────────────────────────────────────────────────────────────────────────
def run_live(rows: int = SIM_ROWS) -> None:
    """
    Run the live simulation loop: read sensor → classify → publish via MQTT.

    Activity 1 — Task 3: connect_with_retry() is checked before the loop.
    The system exits cleanly (exit code 1) rather than crashing with an
    unhandled exception if the broker is unreachable.
    """
    logger.info("=== VerdantWorks IoT — Live Mode (Domain 1: Machine Health) ===")

    # MQTT connection with retry (Activity 1 — Task 3)
    mqtt = MQTTHandler()
    if not mqtt.connect_with_retry():
        logger.error("Cannot start live mode without MQTT broker. Exiting.")
        sys.exit(1)

    topic = MQTT_TOPICS["machine_health"]
    sensor = MachineHealthSensor(machine_id="press-01", seed=None)  # non-deterministic

    logger.info("Publishing to topic: %s", topic)
    logger.info("Press Ctrl+C to stop.\n")

    try:
        for step in range(rows):
            # Activity 1 — Integration contract: sensor.read() returns a dict
            reading = sensor.read()

            # Activity 1 — Task 2 debug point (type check at module boundary)
            logger.debug(
                "[DEBUG] Sensor output: %s | types: temp=%s, ts=%s",
                reading,
                type(reading["temperature_c"]).__name__,
                type(reading["timestamp"]).__name__,
            )

            # Edge classification before publish (no cloud round-trip)
            status = classify_row(pd.Series(reading))
            reading["status"] = status

            # Publish with dead-band filter (Activity 3)
            published = mqtt.publish_with_deadband(
                topic=f"{topic}/{reading['machine_id']}",
                payload=reading,
            )

            # Console dashboard summary (Activity 1 — Task 2 expected output format)
            print(
                f"\n=== IoT Monitor Dashboard ===\n"
                f"Timestamp    : {reading['timestamp']}\n"
                f"Machine      : {reading['machine_id']}\n"
                f"Temperature  : {reading['temperature_c']:.1f} °C\n"
                f"Vibration    : {reading['vibration_g']:.3f} g\n"
                f"Current      : {reading['current_a']:.2f} A\n"
                f"RPM          : {reading['rpm']:.0f}\n"
                f"Status       : {status}\n"
                f"MQTT publish : {'YES' if published else 'filtered'}\n"
                f"============================="
            )

            if status == "CRITICAL":
                logger.warning(
                    "CRITICAL alert on %s — T=%.1f°C Vib=%.3fg I=%.2fA",
                    reading["machine_id"],
                    reading["temperature_c"],
                    reading["vibration_g"],
                    reading["current_a"],
                )

            time.sleep(SIM_INTERVAL_S)

    except KeyboardInterrupt:
        logger.info("Live simulation stopped by user.")
    finally:
        mqtt.disconnect()


# ─────────────────────────────────────────────────────────────────────────────
# Plotting helper
# ─────────────────────────────────────────────────────────────────────────────
def _generate_plots(df: pd.DataFrame) -> None:
    """Generate and save PNG trend charts for the report."""
    try:
        import matplotlib
        matplotlib.use("Agg")   # non-interactive backend — no display required
        import matplotlib.pyplot as plt

        Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)

        # Filter to press-01 for the primary visualisations
        machine_df = df[df["machine_id"] == "press-01"].copy()
        machine_df["timestamp"] = pd.to_datetime(machine_df["timestamp"])

        _plot_series(
            machine_df, "timestamp", ["temperature_c", "temp_ma_10"],
            "Temperature (°C)", "outputs/temperature_trend.png",
            thresholds={"WARNING": 75.0, "CRITICAL": 85.0},
        )
        _plot_series(
            machine_df, "timestamp", ["vibration_g", "vibration_ma_10"],
            "Vibration (g)", "outputs/vibration_trend.png",
            thresholds={"WARNING": 1.20, "CRITICAL": 1.80},
        )
        _plot_series(
            machine_df, "timestamp", ["current_a", "current_ma_10"],
            "Current Draw (A)", "outputs/current_trend.png",
            thresholds={"WARNING": 8.0, "CRITICAL": 10.0},
        )
        _plot_series(
            machine_df, "timestamp", ["risk_score"],
            "Composite Risk Score (0–100)", "outputs/risk_score.png",
            thresholds={"WARNING": 40.0, "CRITICAL": 65.0},
        )
        logger.info("Visualisations written to outputs/")
    except ImportError:
        logger.warning("matplotlib not installed — skipping plot generation.")


def _plot_series(
    df: pd.DataFrame,
    x_col: str,
    y_cols: list,
    ylabel: str,
    path: str,
    thresholds: dict | None = None,
) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12, 4))
    colours = ["#4C9BE8", "#F4A261"]
    for col, colour in zip(y_cols, colours):
        ax.plot(df[x_col], df[col], label=col, color=colour, linewidth=1.2)

    if thresholds:
        palette = {"WARNING": "#F4A261", "CRITICAL": "#E63946"}
        for label, val in thresholds.items():
            ax.axhline(val, color=palette[label], linestyle="--",
                       linewidth=0.9, label=f"{label} threshold")

    ax.set_xlabel("Timestamp")
    ax.set_ylabel(ylabel)
    ax.set_title(f"press-01 — {ylabel}")
    ax.legend(fontsize=8)
    fig.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close(fig)
    logger.debug("Plot saved: %s", path)


# ─────────────────────────────────────────────────────────────────────────────
# CLI entry point
# ─────────────────────────────────────────────────────────────────────────────
def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="VerdantWorks IoT — Domain 1: Machine Health & Predictive Maintenance"
    )
    parser.add_argument(
        "--offline", action="store_true",
        help="Generate dataset and analytics without MQTT (default if no broker).",
    )
    parser.add_argument(
        "--rows", type=int, default=SIM_ROWS,
        help=f"Number of readings to simulate (default: {SIM_ROWS}).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    args = _parse_args()

    if args.offline:
        run_offline(rows=args.rows)
    else:
        run_live(rows=args.rows)
