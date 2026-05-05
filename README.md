# VerdantWorks IoT — Machine Health & Predictive Maintenance
## CPS6XXX Internet of Things — Domain 1 Artefact

A modular, reproducible Python IoT system simulating machine-health telemetry
for VerdantWorks manufacturing at Helix Park smart city. Domain 1 of 4.

---

## Project Structure

```
IOT-Verdants-Works/
├── config.py                   ← shared settings (thresholds, MQTT, paths)
├── main.py                     ← entry point — connects everything
│
├── sensors/
│   └── machine_health.py       ← Domain 1 sensor simulator
│
├── communication/
│   └── mqtt_handler.py         ← MQTT publish with retry + dead-band filter
│
├── analytics/
│   └── machine_analytics.py    ← risk scoring, rolling averages, anomaly detection
│
├── dashboard/
│   └── app.py                  ← multi-domain Streamlit dashboard
│
├── security/
│   └── tls_config.py           ← TLS stubs + STRIDE threat model
│
├── tests/
│   ├── test_iot_utils.py       ← unit tests (Activity 4)
│   └── test_mqtt_handler.py    ← mock-based MQTT tests (Activity 4)
│
├── profiling/
│   └── profile_pipeline.py     ← cProfile harness (Activity 3)
│
├── wokwi/
│   ├── main.py                 ← ESP32 MicroPython sketch
│   ├── diagram.json            ← Wokwi circuit diagram
│   └── wokwi.toml              ← Wokwi project config
│
├── data/                       ← generated CSV datasets
└── outputs/                    ← analysed CSVs, plots, JSON summaries
```

---

## Quick Start

### 1. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Generate dataset and run analytics (no MQTT required)

```bash
python main.py --offline
```

This creates:
- `data/machine_readings.csv` — raw telemetry (3 machines × 200 readings)
- `outputs/machine_analysed.csv` — with status, rolling averages, risk score
- `outputs/machine_summary.json` — KPI summary
- `outputs/temperature_trend.png` — temperature chart with thresholds
- `outputs/vibration_trend.png` — vibration chart
- `outputs/current_trend.png` — current draw chart
- `outputs/risk_score.png` — composite risk score trend
- `outputs/verdantworks.log` — structured log (Activity 2)

### 3. Launch the dashboard

```bash
streamlit run dashboard/app.py
```

Open http://localhost:8501 in your browser.

### 4. Run the test suite (Activity 4)

```bash
pytest tests/ -v
```

Expected: all tests pass (`.` for each).

### 5. Run the profiler (Activity 3)

```bash
python profiling/profile_pipeline.py
```

Prints before/after timing, speedup factor, and MQTT dead-band reduction stats.

### 6. Run live MQTT simulation (requires internet)

```bash
python main.py
```

Publishes to `broker.hivemq.com` on topic `verdantworks/machine-health/press-01`.
If the broker is unreachable the system retries 5× then exits cleanly.

---

## Wokwi Circuit

Open the `wokwi/` folder in [Wokwi](https://wokwi.com) or upload the files manually.

**Circuit components (Domain 1):**

| Component | Wokwi Part | Pin | Industrial Equivalent |
|-----------|-----------|-----|----------------------|
| ESP32 DevKit V1 | wokwi-esp32-devkit-v1 | — | Edge compute node |
| DHT22 | wokwi-dht22 | D15 | Industrial temperature sensor |
| Potentiometer 1 | wokwi-potentiometer | D34 | Vibration accelerometer (g) |
| Potentiometer 2 | wokwi-potentiometer | D35 | Current transformer (A) |
| Red LED | wokwi-led | D2 | WARNING/CRITICAL indicator |
| Green LED | wokwi-led | D19 | NORMAL status indicator |
| Buzzer | wokwi-buzzer | D18 | CRITICAL alarm |

---

## Activity Evidence

| Activity | Evidence Location |
|----------|------------------|
| 1 — Integration | `main.py`, `sensors/`, `communication/`, `dashboard/` |
| 2 — Debugging & Logging | Logging config in `main.py`; Bug A/B comments in `sensors/machine_health.py` |
| 3 — Performance | `profiling/profile_pipeline.py`; dead-band in `communication/mqtt_handler.py` |
| 4 — Testing | `tests/test_iot_utils.py`, `tests/test_mqtt_handler.py` |

---

## Reproducibility

The simulator uses a fixed random seed (`SIM_RANDOM_SEED = 42` in `config.py`).
Running `python main.py --offline` always produces the same dataset and plots.