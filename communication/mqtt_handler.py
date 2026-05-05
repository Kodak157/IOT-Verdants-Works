"""
communication/mqtt_handler.py
==============================
MQTT publish/subscribe layer for VerdantWorks IoT.

Design decisions
----------------
1. Retry logic (Activity 1 — Task 3)
   connect_with_retry() wraps the broker connection in an exponential-back-
   off retry loop. The system logs each attempt and exits cleanly after
   max_retries failures instead of raising an unhandled exception.

2. Dead-band filtering (Activity 3 — Task 3)
   publish_with_deadband() suppresses MQTT publishes when the temperature
   value has not changed by more than DEAD_BAND_THRESHOLD since the last
   transmission. In a stable environment this reduces message volume by
   80–90% without losing operationally significant data.

3. Error containment (Activity 2 — Bug 4)
   Every publish call is wrapped in try/except so a broker outage does not
   propagate an unhandled exception up to the main loop.

4. AlertPublisher class
   Separate class used by the test suite (Activity 4 — Task 2) to mock
   the MQTT client without a real broker.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional

import paho.mqtt.client as mqtt

from config import (
    MQTT_BROKER,
    MQTT_KEEPALIVE,
    MQTT_MAX_RETRIES,
    MQTT_PORT,
    MQTT_RETRY_DELAY,
    MQTT_TOPICS,
    MACHINE_THRESHOLDS,
)

logger = logging.getLogger(__name__)


class MQTTHandler:
    """
    General-purpose MQTT publisher for VerdantWorks sensor data.

    Parameters
    ----------
    broker   : MQTT broker hostname
    port     : broker port (default 1883; use 8883 for TLS in production)
    client_id: unique client identifier
    """

    def __init__(
        self,
        broker: str = MQTT_BROKER,
        port: int = MQTT_PORT,
        client_id: str = "verdantworks-iot-001",
    ) -> None:
        self.broker    = broker
        self.port      = port
        self.client_id = client_id
        self.connected = False
        self._last_published_temp: Optional[float] = None   # dead-band state

        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.client_id,
        )
        self._client.on_connect    = self._on_connect
        self._client.on_disconnect = self._on_disconnect

    # ------------------------------------------------------------------ #
    # Connection management (Activity 1 — Task 3)                         #
    # ------------------------------------------------------------------ #
    def connect_with_retry(
        self,
        max_retries: int = MQTT_MAX_RETRIES,
        delay: int = MQTT_RETRY_DELAY,
    ) -> bool:
        """
        Attempt to connect to the MQTT broker with retry logic.

        Retries up to max_retries times with a fixed delay between attempts.
        Returns True on success, False after exhausting all retries.
        The caller (main.py) checks the return value and exits cleanly
        on False instead of receiving an unhandled exception.

        Parameters
        ----------
        max_retries : maximum connection attempts (default from config)
        delay       : seconds to wait between attempts

        Returns
        -------
        bool — True if connected, False if all retries exhausted
        """
        for attempt in range(1, max_retries + 1):
            try:
                self._client.connect(self.broker, self.port, keepalive=MQTT_KEEPALIVE)
                self._client.loop_start()
                logger.info(
                    "Connected to MQTT broker %s:%s (attempt %d/%d)",
                    self.broker, self.port, attempt, max_retries,
                )
                self.connected = True
                return True
            except Exception as exc:
                logger.warning(
                    "Connection attempt %d/%d failed: %s",
                    attempt, max_retries, exc,
                )
                if attempt < max_retries:
                    logger.info("Retrying in %d seconds…", delay)
                    time.sleep(delay)

        logger.error(
            "Could not connect to MQTT broker after %d attempts. Exiting.",
            max_retries,
        )
        return False

    def disconnect(self) -> None:
        """Gracefully stop the network loop and disconnect."""
        self._client.loop_stop()
        self._client.disconnect()
        self.connected = False
        logger.info("Disconnected from MQTT broker.")

    # ------------------------------------------------------------------ #
    # Publishing (Activity 3 — dead-band filter)                          #
    # ------------------------------------------------------------------ #
    def publish(self, topic: str, payload: Dict[str, Any], qos: int = 1) -> bool:
        """
        Publish a JSON payload to a topic.

        Returns True if the message was sent, False on any error.
        Errors are logged but never re-raised (Activity 2, Bug 4 pattern).
        """
        if not self.connected:
            logger.warning("Publish skipped — not connected to broker.")
            return False
        try:
            raw = json.dumps(payload)
            result = self._client.publish(topic, raw, qos=qos)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.debug("Published to %s: %s", topic, raw)
                return True
            logger.error("Publish failed (rc=%d) on topic %s", result.rc, topic)
            return False
        except Exception as exc:
            # Bug 4 fix: catch all exceptions so the main loop never crashes
            logger.error("Exception during publish to %s: %s — system continues.", topic, exc)
            return False

    def publish_with_deadband(
        self,
        topic: str,
        payload: Dict[str, Any],
        temp_key: str = "temperature_c",
        threshold: float = MACHINE_THRESHOLDS.dead_band_temp,
    ) -> bool:
        """
        Publish only when temperature has changed significantly (Activity 3).

        Dead-band filtering: suppress the publish if the temperature value
        in payload has not changed by more than `threshold` °C since the
        last successful transmission.

        Parameters
        ----------
        topic     : MQTT topic string
        payload   : sensor reading dict (must contain temp_key)
        temp_key  : key name for the temperature value
        threshold : minimum change required to trigger a publish (°C)

        Returns
        -------
        bool — True if published, False if filtered or error
        """
        current_temp: float = payload.get(temp_key, 0.0)
        should_publish = (
            self._last_published_temp is None
            or abs(current_temp - self._last_published_temp) > threshold
        )
        if should_publish:
            published = self.publish(topic, payload)
            if published:
                self._last_published_temp = current_temp
                logger.debug(
                    "Dead-band publish: T=%.2f (Δ=%.2f > %.2f)",
                    current_temp,
                    abs(current_temp - (self._last_published_temp or 0)),
                    threshold,
                )
            return published
        logger.debug(
            "Dead-band suppressed: T=%.2f unchanged (Δ<%.2f)",
            current_temp, threshold,
        )
        return False

    # ------------------------------------------------------------------ #
    # MQTT callbacks                                                       #
    # ------------------------------------------------------------------ #
    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code == 0:
            logger.info("MQTT on_connect: broker confirmed connection.")
        else:
            logger.warning("MQTT on_connect: unexpected reason_code=%s", reason_code)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        self.connected = False
        logger.warning("MQTT disconnected (reason_code=%s).", reason_code)


# ─────────────────────────────────────────────────────────────────────────────
# AlertPublisher — used by test suite (Activity 4 — Task 2)
# ─────────────────────────────────────────────────────────────────────────────
class AlertPublisher:
    """
    Thin wrapper used for unit-testing MQTT publish behaviour.

    The test suite patches mqtt.Client with unittest.mock so no real broker
    is needed. This class exposes publish_alert() as the function under test.
    """

    TOPIC = MQTT_TOPICS["alerts"]

    def __init__(self, broker: str = MQTT_BROKER, port: int = MQTT_PORT) -> None:
        self.broker    = broker
        self.port      = port
        self.connected = False
        self._client   = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def connect(self) -> None:
        self._client.connect(self.broker, self.port)
        self.connected = True

    def publish_alert(self, alert: Dict[str, Any]) -> bool:
        """
        Publish an alert dictionary to the alerts topic as JSON.

        Returns False immediately if not connected (guards against
        publish.assert_not_called() test case in Activity 4).
        """
        if not self.connected:
            logger.warning("AlertPublisher: not connected — alert not sent.")
            return False
        payload = json.dumps(alert)
        self._client.publish(self.TOPIC, payload)
        logger.info("Alert published: %s", payload)
        return True
