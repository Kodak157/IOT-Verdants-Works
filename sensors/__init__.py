"""
sensors — VerdantWorks IoT sensor simulation package.

Each sub-module simulates one operational domain:
    machine_health    — Domain 1: vibration, temperature, current, RPM
    environmental     — Domain 2: air quality, noise, gas (future)
    energy            — Domain 3: power, water, compressed-air (future)
    quality_control   — Domain 4: weight, pressure, conveyor, optical (future)

Usage:
    from sensors.machine_health import MachineHealthSensor
"""
from sensors.machine_health import MachineHealthSensor  # noqa: F401

__all__ = ["MachineHealthSensor"]
