"""
VerdantWorks IoT System — Shared Configuration
===============================================
Central configuration for all four operational domains.
All modules import from here; nothing is hard-coded in individual files.

Domains:
    1. Machine Health & Predictive Maintenance   (active)
    2. Environmental Monitoring & Worker Safety  (future)
    3. Energy & Utilities Management             (future)
    4. Production Line & Quality Control         (future)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

# ─────────────────────────────────────────────────────────────
# MQTT Settings
# ─────────────────────────────────────────────────────────────
MQTT_BROKER    = "broker.hivemq.com"
MQTT_PORT      = 1883
MQTT_KEEPALIVE = 60
MQTT_MAX_RETRIES = 5
MQTT_RETRY_DELAY = 3   # seconds between reconnection attempts

# Per-domain topic prefixes — one machine/zone ID is appended at publish time
MQTT_TOPICS: Dict[str, str] = {
    "machine_health":  "verdantworks/machine-health",
    "environmental":   "verdantworks/environmental",
    "energy":          "verdantworks/energy",
    "quality_control": "verdantworks/quality-control",
    "alerts":          "verdantworks/alerts",
}

# ─────────────────────────────────────────────────────────────
# Domain 1 — Machine Health & Predictive Maintenance
# Sensors: vibration (g), temperature (°C), current (A), RPM
# ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class MachineThresholds:
    """Rule-based alert thresholds for machine-health telemetry."""
    temperature_warning:  float = 75.0    # °C — prolonged exposure degrades insulation
    temperature_critical: float = 85.0    # °C — immediate shutdown risk
    vibration_warning:    float = 1.20    # g  — early bearing wear indicator
    vibration_critical:   float = 1.80    # g  — imminent mechanical failure
    current_warning:      float = 8.0     # A  — elevated load / winding stress
    current_critical:     float = 10.0    # A  — overload, trip risk
    rpm_low_warning:      float = 1_380.0 # RPM — underspeed (slip or overload)
    rpm_high_warning:     float = 1_520.0 # RPM — overspeed (control fault)
    dead_band_temp:       float = 0.5     # °C change required to trigger MQTT publish

MACHINE_THRESHOLDS = MachineThresholds()
MACHINES = ["press-01", "cnc-02", "pump-03"]

# Risk score weights (must sum to 1.0)
RISK_WEIGHT_TEMP    = 0.35
RISK_WEIGHT_VIB     = 0.45
RISK_WEIGHT_CURRENT = 0.20

# ─────────────────────────────────────────────────────────────
# Simulation Settings
# ─────────────────────────────────────────────────────────────
SIM_ROWS        = 200   # readings per run (≈ 200 minutes of telemetry)
SIM_RANDOM_SEED = 42    # fixed seed ensures reproducible datasets
SIM_INTERVAL_S  = 2     # simulated seconds between readings (live mode)

# ─────────────────────────────────────────────────────────────
# File Paths
# ─────────────────────────────────────────────────────────────
DATA_DIR   = "data"
OUTPUT_DIR = "outputs"
DB_PATH    = "data/verdantworks.db"

MACHINE_DATA_PATH   = "data/machine_readings.csv"
MACHINE_OUTPUT_PATH = "outputs/machine_analysed.csv"
MACHINE_SUMMARY_PATH = "outputs/machine_summary.json"
