"""
sensors/machine_health.py
==========================
Domain 1 — Machine Health & Predictive Maintenance

Simulates realistic industrial machine telemetry for three machines
operating across a continuous three-shift cycle at VerdantWorks.

Sensor channels modelled:
    - temperature_c  : bearing/motor temperature (°C)     — via DHT22 on Wokwi
    - vibration_g    : radial vibration amplitude (g)      — potentiometer proxy on Wokwi
    - current_a      : phase current draw (A)              — potentiometer proxy on Wokwi
    - rpm            : rotational speed (RPM)              — derived from current/load model

Fault episodes injected (reproducible with fixed seed):
    Step 65–88  : Progressive bearing-wear → rising vibration + elevated current
    Step 120–138: Thermal overload → temperature spike + elevated current
    2.5% random : Transient fault spike (e.g. momentary short or mechanical impact)

The class interface (read() → dict) follows the Activity 1 integration contract
so main.py can call sensor.read() without knowing internal implementation.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta
from typing import Dict, List

from config import MACHINES, SIM_RANDOM_SEED, SIM_ROWS


class MachineHealthSensor:
    """
    Simulates one industrial machine's sensor array.

    Parameters
    ----------
    machine_id : str
        Identifier (e.g. 'press-01'). Used in MQTT topic and CSV output.
    seed : int | None
        Random seed for reproducibility. None = non-deterministic (live mode).
    """

    def __init__(self, machine_id: str = "press-01", seed: int | None = None) -> None:
        self.machine_id = machine_id
        self._step = 0
        self._rng = random.Random(seed)

    # ------------------------------------------------------------------ #
    # Public interface — Activity 1 integration contract                   #
    # ------------------------------------------------------------------ #
    def read(self) -> Dict[str, float | str]:
        """
        Return one sensor reading as a dictionary.

        Returns
        -------
        dict with keys:
            machine_id    : str
            timestamp     : str  — ISO 8601 with T-separator (Activity 1, Bug B fix)
            temperature_c : float
            vibration_g   : float
            current_a     : float
            rpm           : float
        """
        reading = self._generate_reading(self._step)
        # ISO 8601 format with T-separator (Bug B from Activity 2 explicitly shown)
        reading["timestamp"] = datetime.now().isoformat(timespec="seconds")
        self._step += 1
        return reading

    # ------------------------------------------------------------------ #
    # Dataset generation (offline / reproducible mode)                    #
    # ------------------------------------------------------------------ #
    @staticmethod
    def generate_dataset(
        rows: int = SIM_ROWS,
        path: str = "data/machine_readings.csv",
        seed: int = SIM_RANDOM_SEED,
    ) -> str:
        """
        Write a reproducible CSV dataset covering all three machines.

        The dataset spans rows minutes of telemetry, with fault episodes
        injected at deterministic steps so plots are always identical.

        Parameters
        ----------
        rows  : number of readings per machine
        path  : output CSV file path
        seed  : random seed for full reproducibility

        Returns
        -------
        Absolute path to the written file (str).
        """
        import csv
        from pathlib import Path

        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)

        start = datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=rows)
        fields = [
            "timestamp", "machine_id",
            "temperature_c", "vibration_g", "current_a", "rpm",
        ]

        with output.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for machine in MACHINES:
                sensor = MachineHealthSensor(machine_id=machine, seed=seed)
                for step in range(rows):
                    row = sensor._generate_reading(step)
                    # Timestamps are ISO 8601 strings (Activity 1, Bug B)
                    row["timestamp"] = (
                        start + timedelta(minutes=step)
                    ).isoformat(timespec="seconds")
                    writer.writerow(row)

        return str(output.resolve())

    # ------------------------------------------------------------------ #
    # Internal physics model                                              #
    # ------------------------------------------------------------------ #
    def _generate_reading(self, step: int) -> Dict[str, float | str]:
        """
        Compute one physics-based simulated reading.

        The shift_load factor models the 3-shift cycle (sinusoidal variation
        with a 36-step period ≈ 6-hour shift). All sensor values are floating-
        point numbers — never strings — so downstream calculations are safe
        (Activity 2, Bug A fix: no str() conversions here).
        """
        rng = self._rng

        # Sinusoidal shift load: peaks mid-shift, lighter at start/end
        shift_load = 1.0 + 0.12 * math.sin(step / 18.0)

        # Baseline sensor values with Gaussian noise
        temperature: float = round(rng.gauss(66.0, 2.2) * shift_load, 2)
        vibration:   float = round(max(0.2, rng.gauss(0.65, 0.12)), 3)
        current:     float = round(rng.gauss(6.2, 0.45) * shift_load, 2)
        rpm:         float = round(rng.gauss(1_450.0, 25.0), 1)

        # ── Fault episode 1: bearing-wear (steps 65–88) ────────────────
        # Progressive vibration ramp + elevated current simulates a bearing
        # deteriorating over roughly 23 minutes of operation.
        if 65 <= step <= 88:
            wear_factor = (step - 64) * 0.045
            vibration = round(vibration + wear_factor + rng.uniform(0.0, 0.15), 3)
            current   = round(current + rng.uniform(0.3, 0.9), 2)

        # ── Fault episode 2: thermal overload (steps 120–138) ──────────
        # Temperature ramp simulates blocked cooling vents or coolant loss.
        if 120 <= step <= 138:
            temp_rise = (step - 119) * 1.05
            temperature = round(temperature + temp_rise + rng.uniform(0.0, 2.0), 2)
            current     = round(current + rng.uniform(0.5, 1.2), 2)

        # ── Random transient faults (2.5% probability) ─────────────────
        # Models momentary electrical spikes or mechanical impacts.
        if rng.random() < 0.025:
            temperature = round(temperature + rng.uniform(8.0, 15.0), 2)
            vibration   = round(vibration + rng.uniform(0.3, 0.8), 3)

        return {
            "machine_id":    self.machine_id,
            "temperature_c": temperature,   # float — never str (Bug A)
            "vibration_g":   vibration,     # float — never str (Bug A)
            "current_a":     current,        # float — never str (Bug A)
            "rpm":           rpm,            # float — never str (Bug A)
        }


# ── Self-test ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    sensor = MachineHealthSensor(machine_id="press-01", seed=SIM_RANDOM_SEED)
    print("=== MachineHealthSensor self-test ===")
    for _ in range(3):
        r = sensor.read()
        print(
            f"[{r['timestamp']}] {r['machine_id']} | "
            f"T={r['temperature_c']}°C | "
            f"Vib={r['vibration_g']}g | "
            f"I={r['current_a']}A | "
            f"RPM={r['rpm']}"
        )
    csv_path = MachineHealthSensor.generate_dataset()
    print(f"\nDataset written to: {csv_path}")
