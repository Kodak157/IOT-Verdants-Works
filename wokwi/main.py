# Wokwi MicroPython sketch — VerdantWorks IoT, Domain 1: Machine Health
# =========================================================================
# Circuit: ESP32 DevKit V1
#   Pin 15  — DHT22        (temperature proxy for bearing/motor temp)
#   Pin 34  — Potentiometer (vibration amplitude proxy)
#   Pin 35  — Potentiometer (phase current draw proxy)
#   Pin 2   — Red LED      (WARNING / CRITICAL actuator)
#   Pin 19  — Green LED    (NORMAL status indicator)
#   Pin 18  — Buzzer       (CRITICAL alarm)
#
# Output: JSON telemetry printed to serial every 2 s.
# The Python simulation (sensors/machine_health.py) mirrors this logic.
#
# Thresholds match config.py MachineThresholds:
#   WARNING  : temp >= 75 °C  OR  vib >= 1.20 g  OR  current >= 8.0 A
#   CRITICAL : temp >= 85 °C  OR  vib >= 1.80 g  OR  current >= 10.0 A

from machine import Pin, ADC, PWM
from time import sleep
import dht
import ujson

# ── Pin assignments ────────────────────────────────────────────────────────
DHT_PIN      = 15
VIBRATION_PIN = 34
CURRENT_PIN  = 35
LED_RED_PIN  = 2
LED_GREEN_PIN = 19
BUZZER_PIN   = 18

# ── Sensor and actuator initialisation ────────────────────────────────────
sensor       = dht.DHT22(Pin(DHT_PIN))
vibration_adc = ADC(Pin(VIBRATION_PIN))
vibration_adc.atten(ADC.ATTN_11DB)   # full-scale 3.3 V → maps to 0–4095
current_adc  = ADC(Pin(CURRENT_PIN))
current_adc.atten(ADC.ATTN_11DB)

led_red   = Pin(LED_RED_PIN,   Pin.OUT)
led_green = Pin(LED_GREEN_PIN, Pin.OUT)
buzzer    = PWM(Pin(BUZZER_PIN), freq=1000, duty=0)

# ── Thresholds (must match config.py) ─────────────────────────────────────
TEMP_WARN  = 75.0
TEMP_CRIT  = 85.0
VIB_WARN   = 1.20
VIB_CRIT   = 1.80
CURR_WARN  = 8.0
CURR_CRIT  = 10.0
ADC_MAX    = 4095


def scale(raw, raw_max, target_max):
    """Linear scale ADC reading to engineering units."""
    return round((raw / raw_max) * target_max, 3)


# ── Main loop ──────────────────────────────────────────────────────────────
reading_id = 0

while True:
    try:
        sensor.measure()
        temperature = sensor.temperature()    # float — DHT22 provides real float
    except OSError:
        # DHT22 read failure — use safe fallback value and continue
        temperature = 0.0

    vibration_g = scale(vibration_adc.read(), ADC_MAX, 2.5)
    current_a   = scale(current_adc.read(),   ADC_MAX, 12.0)

    # ── Edge classification (mirrors analytics/machine_analytics.py) ──────
    if (temperature >= TEMP_CRIT
            or vibration_g >= VIB_CRIT
            or current_a >= CURR_CRIT):
        status = "CRITICAL"
        led_red.on()
        led_green.off()
        buzzer.duty(512)   # ~50% duty cycle — audible alarm

    elif (temperature >= TEMP_WARN
            or vibration_g >= VIB_WARN
            or current_a >= CURR_WARN):
        status = "WARNING"
        led_red.on()
        led_green.off()
        buzzer.duty(0)

    else:
        status = "NORMAL"
        led_red.off()
        led_green.on()
        buzzer.duty(0)

    # ── JSON telemetry output to serial (read by serial_bridge.py) ────────
    payload = {
        "machine_id":    "press-01",
        "reading_id":    reading_id,
        "temperature_c": temperature,    # float — never string (Bug A pattern)
        "vibration_g":   vibration_g,
        "current_a":     current_a,
        "status":        status,
    }
    print(ujson.dumps(payload))

    reading_id += 1
    sleep(2)
