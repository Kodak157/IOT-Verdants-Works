"""
tests/test_mqtt_handler.py
===========================
Activity 4 — Task 2: Mock-based MQTT publish tests.

Run with:
    pytest tests/test_mqtt_handler.py -v
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from communication.mqtt_handler import AlertPublisher


@pytest.fixture()
def publisher_connected():
    """AlertPublisher with mocked MQTT client, connected=True."""
    with patch("communication.mqtt_handler.mqtt.Client") as mock_class:
        mock_client = MagicMock()
        mock_class.return_value = mock_client
        mock_client.connect.return_value = None
        pub = AlertPublisher(broker="test_broker", port=1883)
        pub.connected = True
        pub._client = mock_client
        yield pub, mock_client


@pytest.fixture()
def publisher_disconnected():
    """AlertPublisher with mocked MQTT client, connected=False."""
    with patch("communication.mqtt_handler.mqtt.Client") as mock_class:
        mock_client = MagicMock()
        mock_class.return_value = mock_client
        pub = AlertPublisher(broker="test_broker", port=1883)
        pub.connected = False
        pub._client = mock_client
        yield pub, mock_client


class TestAlertPublisher:

    def test_publish_alert_calls_correct_topic(self, publisher_connected):
        """publish_alert() must publish to 'verdantworks/alerts'."""
        pub, mock_client = publisher_connected
        pub.publish_alert({"type": "temperature", "value": 35.0})
        mock_client.publish.assert_called_once()
        topic = mock_client.publish.call_args[0][0]
        assert topic == "verdantworks/alerts"

    def test_publish_alert_payload_is_valid_json(self, publisher_connected):
        """Payload must be parseable JSON with expected fields."""
        pub, mock_client = publisher_connected
        pub.publish_alert({"type": "temperature", "value": 35.0, "message": "Too hot!"})
        raw = mock_client.publish.call_args[0][1]
        parsed = json.loads(raw)
        assert parsed["type"] == "temperature"
        assert parsed["value"] == 35.0

    def test_publish_alert_not_called_when_not_connected(self, publisher_disconnected):
        """When disconnected, publish() must NOT be called."""
        pub, mock_client = publisher_disconnected
        result = pub.publish_alert({"type": "vibration", "value": 2.1})
        mock_client.publish.assert_not_called()
        assert result is False

    def test_publish_alert_temperature_value_preserved_as_number(self, publisher_connected):
        """Temperature must remain a number — not stringified (Bug A pattern)."""
        pub, mock_client = publisher_connected
        pub.publish_alert({"type": "temperature", "value": 88.5})
        raw = mock_client.publish.call_args[0][1]
        parsed = json.loads(raw)
        assert isinstance(parsed["value"], (int, float))
        assert parsed["value"] == 88.5

    def test_publish_alert_called_exactly_once_per_invocation(self, publisher_connected):
        """Each call to publish_alert() triggers exactly one MQTT publish."""
        pub, mock_client = publisher_connected
        pub.publish_alert({"type": "current_overload", "value": 10.5})
        mock_client.publish.assert_called_once()

    def test_publish_alert_all_fields_survive_round_trip(self, publisher_connected):
        """All alert fields must appear intact in the JSON payload."""
        pub, mock_client = publisher_connected
        alert = {"type": "bearing_wear", "machine_id": "press-01",
                 "value": 1.92, "threshold": 1.80}
        pub.publish_alert(alert)
        raw = mock_client.publish.call_args[0][1]
        parsed = json.loads(raw)
        for key, expected in alert.items():
            assert parsed[key] == expected


class TestMachineHealthSensorOutput:
    """Sensor output structure and type tests."""

    def test_sensor_read_returns_dict(self):
        from sensors.machine_health import MachineHealthSensor
        assert isinstance(MachineHealthSensor(seed=42).read(), dict)

    def test_sensor_read_contains_required_keys(self):
        from sensors.machine_health import MachineHealthSensor
        reading = MachineHealthSensor(seed=42).read()
        required = {"machine_id", "timestamp", "temperature_c",
                    "vibration_g", "current_a", "rpm"}
        assert required.issubset(reading.keys())

    def test_sensor_temperature_is_float_not_string(self):
        """Activity 1 Bug A — temperature must never be a string."""
        from sensors.machine_health import MachineHealthSensor
        reading = MachineHealthSensor(seed=42).read()
        assert isinstance(reading["temperature_c"], float)

    def test_sensor_timestamp_uses_iso8601_t_separator(self):
        """Activity 1 Bug B — timestamp must use T-separator not space."""
        from sensors.machine_health import MachineHealthSensor
        ts = MachineHealthSensor(seed=42).read()["timestamp"]
        assert "T" in ts and " " not in ts
