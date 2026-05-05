"""
communication — MQTT publish/subscribe layer for VerdantWorks IoT.

Handles:
    - Broker connection with configurable retry (Activity 1 — Task 3)
    - Dead-band filtering to suppress redundant publishes (Activity 3)
    - Structured error handling so the system never crashes on network loss

Usage:
    from communication.mqtt_handler import MQTTHandler
"""
from communication.mqtt_handler import MQTTHandler  # noqa: F401

__all__ = ["MQTTHandler"]
