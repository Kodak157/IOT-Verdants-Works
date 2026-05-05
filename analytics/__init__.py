"""
analytics — Edge and cloud processing modules for VerdantWorks IoT.

Each sub-module processes one operational domain:
    machine_analytics      — Domain 1: risk scoring, rolling averages, anomaly detection
    environmental_analytics — Domain 2: AQI, zone safety (future)
    energy_analytics        — Domain 3: EEI, peak-demand detection (future)
    quality_analytics       — Domain 4: SPC charts, defect-rate tracking (future)

Usage:
    from analytics.machine_analytics import add_analytics, classify_row, summary
"""
from analytics.machine_analytics import add_analytics, classify_row, summary  # noqa: F401

__all__ = ["add_analytics", "classify_row", "summary"]
