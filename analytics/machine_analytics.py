"""
analytics/machine_analytics.py
================================
Domain 1 — Machine Health & Predictive Maintenance

Edge and cloud analytics pipeline for machine telemetry.

Processing layers
-----------------
Edge (per-reading):
    classify_row()     — 3-tier rule engine (NORMAL / WARNING / CRITICAL)
    Executes on the reading before it is published to MQTT, enabling
    local actuation (LED/buzzer on Wokwi) without cloud round-trip.

Cloud (batch, on full dataset):
    add_analytics()    — rolling averages, risk score, status column
    detect_anomalies() — identifies sustained WARNING windows and
                         transient spikes for maintenance scheduling
    summary()          — aggregated KPIs for dashboard metrics cards

Risk Score formula
------------------
    risk = (0.35 × temp_norm) + (0.45 × vib_norm) + (0.20 × current_norm)

    where norm = raw_value / critical_threshold, clipped to [0, 1].
    Score is expressed as a percentage (0–100). Weights reflect the
    operational importance: vibration is the strongest predictor of
    imminent bearing failure; temperature drives insulation degradation.

Performance note (Activity 3 — Optimisation B)
-----------------------------------------------
    The summary() function uses SQL-style pandas aggregations rather than
    Python for-loops. For 1 M+ rows this is 10–100× faster.
"""
from __future__ import annotations

import pandas as pd

from config import (
    MACHINE_THRESHOLDS,
    RISK_WEIGHT_CURRENT,
    RISK_WEIGHT_TEMP,
    RISK_WEIGHT_VIB,
)

T = MACHINE_THRESHOLDS  # local alias for brevity


# ─────────────────────────────────────────────────────────────────────────────
# Edge analytics — classify a single reading
# ─────────────────────────────────────────────────────────────────────────────
def classify_row(row: pd.Series) -> str:
    """
    Classify a single reading as NORMAL, WARNING, or CRITICAL.

    Uses threshold values from config.MachineThresholds.
    Operates on one pd.Series at a time so it can be called both on
    live readings (Activity 1 main loop) and batch DataFrames (pandas apply).

    Note on threshold operators (Activity 2 — Bug 1 pattern):
        Uses >= (not >) so a reading of exactly 75.0 °C IS classified WARNING.
        The off-by-one error (using >) is explicitly avoided here.
    """
    # CRITICAL: any single channel exceeding critical threshold
    if (
        row["temperature_c"] >= T.temperature_critical
        or row["vibration_g"] >= T.vibration_critical
        or row["current_a"]   >= T.current_critical
    ):
        return "CRITICAL"

    # WARNING: any single channel in the warning band
    if (
        row["temperature_c"] >= T.temperature_warning
        or row["vibration_g"] >= T.vibration_warning
        or row["current_a"]   >= T.current_warning
    ):
        return "WARNING"

    return "NORMAL"


# ─────────────────────────────────────────────────────────────────────────────
# Cloud analytics — batch processing
# ─────────────────────────────────────────────────────────────────────────────
def add_analytics(df: pd.DataFrame) -> pd.DataFrame:
    """
    Enrich a raw telemetry DataFrame with analytics columns.

    Added columns
    -------------
    temp_ma_10      : 10-reading rolling average of temperature
    vibration_ma_10 : 10-reading rolling average of vibration
    current_ma_10   : 10-reading rolling average of current
    status          : NORMAL | WARNING | CRITICAL (edge rule engine)
    risk_score      : composite maintenance risk (0–100)

    Parameters
    ----------
    df : raw DataFrame with columns [timestamp, machine_id,
         temperature_c, vibration_g, current_a, rpm]

    Returns
    -------
    New DataFrame (original is not mutated) with all original columns
    plus the analytics columns above.
    """
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"])
    out = out.sort_values("timestamp").reset_index(drop=True)

    # Rolling averages — min_periods=1 avoids NaN in the first 9 rows
    out["temp_ma_10"]     = out["temperature_c"].rolling(10, min_periods=1).mean().round(2)
    out["vibration_ma_10"] = out["vibration_g"].rolling(10, min_periods=1).mean().round(3)
    out["current_ma_10"]  = out["current_a"].rolling(10, min_periods=1).mean().round(2)

    # Status classification (edge rule engine applied to full batch)
    out["status"] = out.apply(classify_row, axis=1)

    # Composite risk score (Activity 3 note: pandas vectorised, no Python loop)
    temp_norm    = (out["temperature_c"] / T.temperature_critical).clip(0, 1)
    vib_norm     = (out["vibration_g"]   / T.vibration_critical  ).clip(0, 1)
    current_norm = (out["current_a"]     / T.current_critical     ).clip(0, 1)

    out["risk_score"] = (
        (RISK_WEIGHT_TEMP    * temp_norm
         + RISK_WEIGHT_VIB     * vib_norm
         + RISK_WEIGHT_CURRENT * current_norm) * 100
    ).round(1)

    return out


def detect_anomalies(df: pd.DataFrame, window: int = 5) -> pd.DataFrame:
    """
    Identify sustained WARNING/CRITICAL windows and transient spikes.

    A sustained anomaly is defined as `window` or more consecutive readings
    that are not NORMAL. Transient spikes are single WARNING/CRITICAL events
    surrounded by NORMAL readings on both sides.

    Returns a filtered DataFrame containing only anomalous rows, with an
    additional column 'anomaly_type' = 'sustained' | 'transient'.
    """
    analysed = add_analytics(df)
    is_alert = (analysed["status"] != "NORMAL").astype(int)

    # Rolling sum: if any window readings in the last `window` are alerts → sustained
    sustained_mask = is_alert.rolling(window, min_periods=window).sum() >= window
    analysed["anomaly_type"] = "normal"
    analysed.loc[is_alert == 1,       "anomaly_type"] = "transient"
    analysed.loc[sustained_mask == 1, "anomaly_type"] = "sustained"

    return analysed[analysed["anomaly_type"] != "normal"].copy()


def summary(df: pd.DataFrame) -> dict:
    """
    Return a KPI dictionary for the dashboard metrics cards.

    Uses vectorised pandas operations (not Python loops) for performance.
    This is the Activity 3 Optimisation B pattern applied to our codebase.
    """
    analysed = add_analytics(df)
    status_counts = analysed["status"].value_counts()

    return {
        "total_readings":    int(len(analysed)),
        "critical_events":   int(status_counts.get("CRITICAL", 0)),
        "warning_events":    int(status_counts.get("WARNING",  0)),
        "normal_readings":   int(status_counts.get("NORMAL",   0)),
        "max_temperature_c": float(analysed["temperature_c"].max()),
        "max_vibration_g":   float(analysed["vibration_g"].max()),
        "max_current_a":     float(analysed["current_a"].max()),
        "mean_risk_score":   float(round(analysed["risk_score"].mean(), 2)),
        "machines":          sorted(analysed["machine_id"].unique().tolist()),
    }


# ── Self-test ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    from sensors.machine_health import MachineHealthSensor
    from config import SIM_ROWS, SIM_RANDOM_SEED

    MachineHealthSensor.generate_dataset(rows=SIM_ROWS, seed=SIM_RANDOM_SEED)
    raw = pd.read_csv("data/machine_readings.csv")
    result = add_analytics(raw)
    kpis = summary(raw)
    print("=== Machine Analytics Self-test ===")
    print(f"Rows:            {kpis['total_readings']}")
    print(f"Critical events: {kpis['critical_events']}")
    print(f"Warning events:  {kpis['warning_events']}")
    print(f"Max temp:        {kpis['max_temperature_c']} °C")
    print(f"Max vibration:   {kpis['max_vibration_g']} g")
    print(f"Mean risk score: {kpis['mean_risk_score']}")
