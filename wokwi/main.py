# wokwi/main.py — VerdantWorks IoT, All 4 Domains
# =================================================================
# Activity 1 — Integration : All 4 domains read, classified, and
#              published as structured JSON via serial (MQTT bridge).
# Activity 2 — Debugging   : Structured log lines with [LEVEL] tags
#              and sensor-fault detection on every read cycle.
# Activity 3 — Performance : Dead-band filter suppresses duplicate
#              MQTT publishes; rolling 5-sample moving average
#              smooths ADC noise on device (no cloud round-trip).
# Activity 4 — Testing     : Self-test() validates sensor ranges and
#              classification engine at boot before entering main loop.
#
# EDGE COMPUTING LAYER (runs entirely on ESP32, no cloud needed):
#   TrendDetector   — detects RISING/FALLING/STABLE trend per sensor
#   AnomalyTracker  — distinguishes transient spikes from sustained faults
#   EdgeSummary     — estimates time-to-threshold for predictive maintenance
#   classify_d1-d4  — 3-tier rule engines (NORMAL/WARNING/CRITICAL)
#   risk_score_d1   — composite weighted risk score 0-100
# =================================================================

from machine import Pin, ADC, PWM, I2C, time_pulse_us
from time   import sleep, sleep_us, ticks_ms
import ujson
import ssd1306   # wokwi/ssd1306.py — bundled driver

# ─────────────────────────────────────────────────────────────────
# Constants & Thresholds (mirrors config.py MachineThresholds)
# ─────────────────────────────────────────────────────────────────
ADC_MAX = 4095

# Domain 1 — Machine Health
D1_TEMP_WARN  = 75.0;  D1_TEMP_CRIT  = 85.0   # °C
D1_CURR_WARN  = 8.0;   D1_CURR_CRIT  = 10.0   # A
D1_VIB_WARN   = 1.20;  D1_VIB_CRIT   = 1.80   # g
# Risk score weights (must sum to 1.0)
W_TEMP = 0.35; W_VIB = 0.45; W_CURR = 0.20

# Domain 2 — Environmental
D2_CO2_WARN   = 1000.0; D2_CO2_CRIT  = 2000.0  # ppm
D2_NOISE_WARN =   80.0; D2_NOISE_CRIT = 100.0  # dB
D2_GAS_WARN   =  500.0; D2_GAS_CRIT  =  800.0  # ppm

# Domain 3 — Energy
D3_POWER_WARN = 400.0                           # kW
D3_FLOW_WARN  =  85.0                           # L/min

# Domain 4 — Quality Control
D4_CONV_LOW   =  50.0; D4_CONV_HIGH = 180.0    # RPM
D4_DIST_WARN  =  10.0                           # cm — object too close

# Dead-band: minimum change before a publish is counted
DB_TEMP  = 0.5; DB_VIB = 0.02; DB_CURR = 0.1

# ─────────────────────────────────────────────────────────────────
# Utility — structured serial logging (Activity 2)
# ─────────────────────────────────────────────────────────────────
def log(level, msg):
    """Emit a structured log line to serial — mirrors main.py logging."""
    print("[{}] {} ts={}ms".format(level, msg, ticks_ms()))

# ─────────────────────────────────────────────────────────────────
# Utility — ADC scale + rolling average (Activity 3 — Opt A)
# ─────────────────────────────────────────────────────────────────
def adc_scale(raw, lo, hi):
    return round(lo + (raw / ADC_MAX) * (hi - lo), 3)

class RollingAvg:
    """5-sample on-device moving average — reduces ADC noise."""
    def __init__(self, size=5):
        self._buf = [0.0] * size; self._n = size; self._i = 0
    def update(self, v):
        self._buf[self._i % self._n] = v
        self._i += 1
        return round(sum(self._buf) / min(self._i, self._n), 3)

# ─────────────────────────────────────────────────────────────────
# Utility — dead-band filter (Activity 3 — Opt B)
# ─────────────────────────────────────────────────────────────────
class DeadBand:
    """Suppress publish if value hasn't changed beyond threshold."""
    def __init__(self, band): self._band = band; self._last = None
    def changed(self, v):
        if self._last is None or abs(v - self._last) >= self._band:
            self._last = v; return True
        return False

# ─────────────────────────────────────────────────────────────────
# EDGE COMPUTING — Trend Detector
# Detects whether a sensor value is RISING, FALLING, or STABLE
# by comparing the current rolling average against the previous one.
# This enables predictive action BEFORE a threshold is breached.
# ─────────────────────────────────────────────────────────────────
class TrendDetector:
    """On-device trend classification — no cloud round-trip required."""
    def __init__(self, sensitivity=0.05):
        self._prev  = None
        self._sens  = sensitivity   # minimum delta to count as a trend

    def update(self, v):
        """Return 'RISING', 'FALLING', or 'STABLE'."""
        if self._prev is None:
            self._prev = v
            return "STABLE"
        delta = v - self._prev
        self._prev = v
        if delta > self._sens:   return "RISING"
        if delta < -self._sens:  return "FALLING"
        return "STABLE"

# ─────────────────────────────────────────────────────────────────
# EDGE COMPUTING — Anomaly Tracker
# Counts consecutive non-NORMAL readings.
# < 2 consecutive = transient spike (sensor noise / momentary event)
# >= 2 consecutive = sustained fault (requires maintenance action)
# This mirrors detect_anomalies() in analytics/machine_analytics.py
# but runs entirely on the ESP32 with O(1) memory.
# ─────────────────────────────────────────────────────────────────
class AnomalyTracker:
    """Classify faults as transient spikes or sustained degradation."""
    def __init__(self, sustain_threshold=2):
        self._count = 0
        self._thresh = sustain_threshold

    def update(self, status):
        """
        Returns:
            'sustained' — >= sustain_threshold consecutive non-NORMAL readings
            'transient' — single non-NORMAL reading surrounded by NORMAL
            'normal'    — current reading is NORMAL
        """
        if status == "NORMAL":
            self._count = 0
            return "normal"
        self._count += 1
        return "sustained" if self._count >= self._thresh else "transient"

# ─────────────────────────────────────────────────────────────────
# EDGE COMPUTING — Predictive Maintenance (Time-to-Threshold)
# Estimates how many readings remain before a value crosses the
# WARNING threshold, using simple linear extrapolation of recent trend.
# Returns None if stable/falling or if insufficient data.
# ─────────────────────────────────────────────────────────────────
class EdgePredictor:
    """Lightweight linear extrapolation for time-to-threshold estimation."""
    def __init__(self, window=5):
        self._buf  = []
        self._win  = window

    def update(self, v, threshold):
        """
        Returns estimated readings until threshold is reached, or None.
        At 2s per reading: multiply by 2 for seconds-to-threshold.
        """
        self._buf.append(v)
        if len(self._buf) > self._win:
            self._buf.pop(0)
        if len(self._buf) < 2:
            return None
        # Linear slope over last N readings
        slope = (self._buf[-1] - self._buf[0]) / (len(self._buf) - 1)
        if slope <= 0 or v >= threshold:
            return None   # not rising toward threshold
        gap = threshold - v
        readings_left = int(gap / slope)
        return readings_left if readings_left > 0 else 0

# ─────────────────────────────────────────────────────────────────
# I2C + OLED
# ─────────────────────────────────────────────────────────────────
i2c  = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

def oled_show(lines):
    oled.fill(0)
    for i, ln in enumerate(lines[:8]):
        oled.text(str(ln)[:16], 0, i * 8)
    oled.show()

oled_show(["VerdantWorks IoT", "================", "Booting...", "",
           "D1 MachineHealth", "D2 Environmental", "D3 Energy", "D4 Quality"])
log("INFO", "Boot — VerdantWorks IoT All 4 Domains")
sleep(1)

# ─────────────────────────────────────────────────────────────────
# MPU6050 — vibration (Domain 1)
# ─────────────────────────────────────────────────────────────────
MPU_ADDR = 0x68
_mpu_ok  = False
try:
    i2c.writeto_mem(MPU_ADDR, 0x6B, b'\x00')  # wake up
    _mpu_ok = True
    log("INFO", "MPU6050 online")
except Exception as e:
    log("WARN", "MPU6050 not found: {}".format(e))

_vib_avg = RollingAvg()

def read_vibration():
    if not _mpu_ok:
        return 0.0
    try:
        raw = i2c.readfrom_mem(MPU_ADDR, 0x3B, 6)
        def s16(a, b):
            v = (a << 8 | b)
            return (v - 65536) if v > 32767 else v
        ax = s16(raw[0], raw[1]) / 16384.0
        ay = s16(raw[2], raw[3]) / 16384.0
        az = s16(raw[4], raw[5]) / 16384.0
        mag = (ax*ax + ay*ay + az*az) ** 0.5
        return _vib_avg.update(round(mag, 3))
    except Exception as e:
        log("ERROR", "MPU6050 read fail: {}".format(e))
        return 0.0

# ─────────────────────────────────────────────────────────────────
# DS18B20 — machine temperature (Domain 1)
# ─────────────────────────────────────────────────────────────────
import onewire, ds18x20
_ow   = onewire.OneWire(Pin(15))
_ds   = ds18x20.DS18X20(_ow)
_roms = _ds.scan()
_ds_temp = 20.0
if _roms:
    log("INFO", "DS18B20 found roms={}".format(len(_roms)))
else:
    log("WARN", "DS18B20 no device on bus")

_temp_avg = RollingAvg()

def trigger_ds18b20():
    try: _ds.convert_temp()
    except: pass

def read_ds18b20():
    global _ds_temp
    try:
        if _roms:
            _ds_temp = _ds.read_temp(_roms[0])
    except Exception as e:
        log("ERROR", "DS18B20 read fail: {}".format(e))
    return _temp_avg.update(_ds_temp)

# ─────────────────────────────────────────────────────────────────
# Domain 1 ADC sensors + dead-band filters
# ─────────────────────────────────────────────────────────────────
p_curr = ADC(Pin(34)); p_curr.atten(ADC.ATTN_11DB)
p_rpm  = ADC(Pin(35)); p_rpm.atten(ADC.ATTN_11DB)
p_load = ADC(Pin(32)); p_load.atten(ADC.ATTN_11DB)

_curr_avg = RollingAvg()
_db_temp  = DeadBand(DB_TEMP)
_db_curr  = DeadBand(DB_CURR)
_db_vib   = DeadBand(DB_VIB)

# Edge computing instances for Domain 1
_trend_temp  = TrendDetector(sensitivity=0.3)   # temp trend on ESP32
_anomaly_d1  = AnomalyTracker(sustain_threshold=2)
_predict_d1  = EdgePredictor(window=5)          # time-to-WARNING estimate

# ─────────────────────────────────────────────────────────────────
# Domain 2
# ─────────────────────────────────────────────────────────────────
import dht as _dht_mod
_dht2   = _dht_mod.DHT22(Pin(4))
buzzer  = PWM(Pin(18), freq=1000, duty=0)
p_co2   = ADC(Pin(25)); p_co2.atten(ADC.ATTN_11DB)
p_noise = ADC(Pin(26)); p_noise.atten(ADC.ATTN_11DB)
p_gas   = ADC(Pin(27)); p_gas.atten(ADC.ATTN_11DB)
_d2_temp = 20.0; _d2_hum = 50.0

def read_dht():
    global _d2_temp, _d2_hum
    try:
        _dht2.measure()
        _d2_temp = _dht2.temperature()
        _d2_hum  = _dht2.humidity()
    except Exception as e:
        log("WARN", "DHT22 fail: {}".format(e))
    return _d2_temp, _d2_hum

# ─────────────────────────────────────────────────────────────────
# Domain 3
# ─────────────────────────────────────────────────────────────────
p_power = ADC(Pin(36)); p_power.atten(ADC.ATTN_11DB)
p_flow  = ADC(Pin(39)); p_flow.atten(ADC.ATTN_11DB)

# ─────────────────────────────────────────────────────────────────
# Domain 4
# ─────────────────────────────────────────────────────────────────
p_conv   = ADC(Pin(13)); p_conv.atten(ADC.ATTN_11DB)
p_weight = ADC(Pin(14)); p_weight.atten(ADC.ATTN_11DB)
_trig    = Pin(5,  Pin.OUT)
_echo    = Pin(19, Pin.IN)

def measure_dist():
    try:
        _trig.off(); sleep_us(2)
        _trig.on();  sleep_us(10); _trig.off()
        d = time_pulse_us(_echo, 1, 30000)
        return round((d / 2) / 29.1, 1) if d > 0 else 999.0
    except:
        return 999.0

# ─────────────────────────────────────────────────────────────────
# Status LEDs (one per domain)
# ─────────────────────────────────────────────────────────────────
led1 = Pin(2,  Pin.OUT)   # D1
led2 = Pin(23, Pin.OUT)   # D2
led3 = Pin(16, Pin.OUT)   # D3
led4 = Pin(17, Pin.OUT)   # D4

# ─────────────────────────────────────────────────────────────────
# Classification engine (Activity 1 — edge intelligence)
# ─────────────────────────────────────────────────────────────────
def classify_d1(temp, vib, curr):
    """3-tier rule engine — mirrors analytics/machine_analytics.py classify_row()."""
    if temp >= D1_TEMP_CRIT or vib >= D1_VIB_CRIT or curr >= D1_CURR_CRIT:
        return "CRITICAL"
    if temp >= D1_TEMP_WARN or vib >= D1_VIB_WARN or curr >= D1_CURR_WARN:
        return "WARNING"
    return "NORMAL"

def risk_score_d1(temp, vib, curr):
    """Composite maintenance risk 0-100 — matches cloud risk_score formula."""
    tn = min(temp / D1_TEMP_CRIT,  1.0)
    vn = min(vib  / D1_VIB_CRIT,  1.0)
    cn = min(curr / D1_CURR_CRIT, 1.0)
    return round((W_TEMP * tn + W_VIB * vn + W_CURR * cn) * 100, 1)

def classify_d2(co2, noise, gas):
    if co2 >= D2_CO2_CRIT or noise >= D2_NOISE_CRIT or gas >= D2_GAS_CRIT:
        return "CRITICAL"
    if co2 >= D2_CO2_WARN or noise >= D2_NOISE_WARN or gas >= D2_GAS_WARN:
        return "WARNING"
    return "NORMAL"

def classify_d3(power, flow):
    if power >= D3_POWER_WARN or flow >= D3_FLOW_WARN:
        return "WARNING"
    return "NORMAL"

def classify_d4(conv, dist):
    if conv < D4_CONV_LOW or conv > D4_CONV_HIGH or dist < D4_DIST_WARN:
        return "WARNING"
    return "NORMAL"

# ─────────────────────────────────────────────────────────────────
# System-level alert aggregation
# ─────────────────────────────────────────────────────────────────
def system_status(s1, s2, s3, s4):
    """Aggregate worst-case status across all 4 domains."""
    if "CRITICAL" in (s1, s2, s3, s4): return "CRITICAL"
    if "WARNING"  in (s1, s2, s3, s4): return "WARNING"
    return "NORMAL"

# ─────────────────────────────────────────────────────────────────
# Activity 4 — Boot self-test
# ─────────────────────────────────────────────────────────────────
def self_test():
    """Validate classification engine and risk score at boot."""
    log("INFO", "Self-test START")
    errors = 0

    # Test 1: CRITICAL at threshold
    if classify_d1(85.0, 0, 0) != "CRITICAL":
        log("ERROR", "FAIL: T=85 must be CRITICAL"); errors += 1

    # Test 2: WARNING band
    if classify_d1(75.0, 0, 0) != "WARNING":
        log("ERROR", "FAIL: T=75 must be WARNING"); errors += 1

    # Test 3: NORMAL below thresholds
    if classify_d1(50.0, 0.5, 3.0) != "NORMAL":
        log("ERROR", "FAIL: T=50 vib=0.5 curr=3 must be NORMAL"); errors += 1

    # Test 4: Risk score bounds
    r = risk_score_d1(0, 0, 0)
    if r != 0.0:
        log("ERROR", "FAIL: zero inputs risk must be 0"); errors += 1

    r_max = risk_score_d1(D1_TEMP_CRIT, D1_VIB_CRIT, D1_CURR_CRIT)
    if r_max != 100.0:
        log("ERROR", "FAIL: max inputs risk must be 100"); errors += 1

    # Test 5: ADC scaler
    if adc_scale(0, 0, 100) != 0.0 or adc_scale(ADC_MAX, 0, 100) != 100.0:
        log("ERROR", "FAIL: adc_scale boundary"); errors += 1

    if errors == 0:
        log("INFO", "Self-test PASSED 6/6")
        oled_show(["Self-test", "PASSED 6/6", "", "Starting loop..."])
    else:
        log("WARN", "Self-test FAILED {}/6".format(errors))
        oled_show(["Self-test", "WARN {}/6 err".format(errors)])
    sleep(1)

self_test()

# ─────────────────────────────────────────────────────────────────
# Main loop — Activity 1: Integration contract
# ─────────────────────────────────────────────────────────────────
reading_id    = 0
mqtt_suppressed = 0   # dead-band suppression counter

while True:
    trigger_ds18b20()   # start DS18B20 conversion (non-blocking)

    # ── Domain 1 reads ──────────────────────────────────────────
    mach_temp = read_ds18b20()
    vibration = read_vibration()
    current_a = _curr_avg.update(adc_scale(p_curr.read(), 0.0, 12.0))
    rpm       = adc_scale(p_rpm.read(), 0.0, 3000.0)
    load_pct  = adc_scale(p_load.read(), 0.0, 100.0)
    risk      = risk_score_d1(mach_temp, vibration, current_a)
    st1       = classify_d1(mach_temp, vibration, current_a)

    # Dead-band check (Activity 3 — suppresses unchanged readings)
    d1_publish = _db_temp.changed(mach_temp) or _db_curr.changed(current_a) or _db_vib.changed(vibration)
    if not d1_publish:
        mqtt_suppressed += 1

    # ── EDGE COMPUTING — runs on ESP32, no cloud needed ──────────
    temp_trend   = _trend_temp.update(mach_temp)         # RISING/FALLING/STABLE
    anomaly_type = _anomaly_d1.update(st1)               # normal/transient/sustained
    readings_to_warn = _predict_d1.update(mach_temp, D1_TEMP_WARN)  # time-to-threshold
    secs_to_warn = (readings_to_warn * 2) if readings_to_warn is not None else None

    # Log edge intelligence findings
    if temp_trend == "RISING" and st1 == "NORMAL":
        log("EDGE", "Temp RISING: {:.1f}C — approaching WARNING at {}C".format(
            mach_temp, D1_TEMP_WARN))
    if anomaly_type == "sustained":
        log("EDGE", "SUSTAINED fault on D1: {} — schedule maintenance".format(st1))
    elif anomaly_type == "transient":
        log("EDGE", "Transient spike on D1 — monitoring")
    if secs_to_warn is not None and secs_to_warn < 60:
        log("EDGE", "PREDICT: D1 temp WARNING in ~{}s".format(secs_to_warn))

    # ── Domain 2 reads ──────────────────────────────────────────
    amb_temp, humidity = read_dht()
    co2_ppm  = adc_scale(p_co2.read(),   400.0, 5000.0)
    noise_db = adc_scale(p_noise.read(),  30.0,  120.0)
    gas_ppm  = adc_scale(p_gas.read(),    0.0,  1000.0)
    st2      = classify_d2(co2_ppm, noise_db, gas_ppm)

    # ── Domain 3 reads ──────────────────────────────────────────
    power_kw = adc_scale(p_power.read(), 0.0, 500.0)
    flow_lpm = adc_scale(p_flow.read(),  0.0, 100.0)
    st3      = classify_d3(power_kw, flow_lpm)

    # ── Domain 4 reads ──────────────────────────────────────────
    conv_rpm  = adc_scale(p_conv.read(),   0.0, 200.0)
    weight_kg = adc_scale(p_weight.read(), 0.0,  50.0)
    dist_cm   = measure_dist()
    st4       = classify_d4(conv_rpm, dist_cm)

    # ── System-level aggregation ─────────────────────────────────
    sys_st = system_status(st1, st2, st3, st4)

    # ── Actuators ────────────────────────────────────────────────
    led1.value(0 if st1 == "NORMAL" else 1)
    led2.value(0 if st2 == "NORMAL" else 1)
    led3.value(0 if st3 == "NORMAL" else 1)
    led4.value(0 if st4 == "NORMAL" else 1)
    # Buzzer: 1 kHz on CRITICAL, 500 Hz on WARNING, silent on NORMAL
    if sys_st == "CRITICAL":
        buzzer.freq(1000); buzzer.duty(512)
    elif sys_st == "WARNING":
        buzzer.freq(500);  buzzer.duty(256)
    else:
        buzzer.duty(0)

    # ── Activity 2 — structured debug log ────────────────────────
    if st1 != "NORMAL":
        log("WARN", "D1 {} T={:.1f}C Vib={:.2f}g I={:.1f}A Risk={:.0f}".format(
            st1, mach_temp, vibration, current_a, risk))
    if st2 != "NORMAL":
        log("WARN", "D2 {} CO2={:.0f}ppm Noise={:.0f}dB Gas={:.0f}ppm".format(
            st2, co2_ppm, noise_db, gas_ppm))

    # ── OLED display (8 lines × 16 chars) ───────────────────────
    pub_str  = "PUB" if d1_publish else "SKIP"
    ttw_str  = "{}s".format(secs_to_warn) if secs_to_warn is not None else "--"
    oled_show([
        "SYS:{}".format(sys_st[:4]),
        "D1:{} R={:.0f}%".format(st1[:4], risk),
        "T={:.0f}C {}".format(mach_temp, temp_trend[:3]),
        "D2:{} CO2={:.0f}p".format(st2[:4], co2_ppm),
        "D3:{} P={:.0f}kW".format(st3[:4], power_kw),
        "D4:{} S={:.0f}rpm".format(st4[:4], conv_rpm),
        "AnomD1:{} TTW:{}s".format(anomaly_type[:3], ttw_str),
        "ID:{} Sk:{}".format(reading_id, mqtt_suppressed),
    ])

    # ── Serial JSON telemetry (Activity 1 — integration output) ──
    print(ujson.dumps({
        "schema":     "verdantworks-v2",
        "id":         reading_id,
        "ts_ms":      ticks_ms(),
        "sys_status": sys_st,
        "d1_publish": d1_publish,
        "d1": {
            "label":      "Machine Health",
            "machine_id": "press-01",
            "temp_c":     mach_temp,
            "vib_g":      vibration,
            "curr_a":     current_a,
            "rpm":        rpm,
            "load_pct":   load_pct,
            "risk_score": risk,
            "status":     st1,
        },
        "d2": {
            "label":    "Environmental",
            "zone":     "factory-floor",
            "amb_c":    amb_temp,
            "hum_pct":  humidity,
            "co2_ppm":  co2_ppm,
            "noise_db": noise_db,
            "gas_ppm":  gas_ppm,
            "status":   st2,
        },
        "d3": {
            "label":    "Energy",
            "unit":     "helix-grid",
            "power_kw": power_kw,
            "flow_lpm": flow_lpm,
            "status":   st3,
        },
        "d4": {
            "label":     "Quality Control",
            "line":      "line-01",
            "conv_rpm":  conv_rpm,
            "weight_kg": weight_kg,
            "dist_cm":   dist_cm,
            "status":    st4,
        },
        "edge": {
            "temp_trend":      temp_trend,
            "anomaly_type":    anomaly_type,
            "secs_to_warning": secs_to_warn,
            "risk_score":      risk,
            "mqtt_suppressed": mqtt_suppressed,
            "d1_publish":      d1_publish,
        },
    }))

    reading_id += 1
    sleep(2)
