"""
tests/test_iot_utils.py
========================
Activity 4 — Unit tests for Domain 1 IoT utility functions.

Tests cover:
    - celsius_to_fahrenheit() — boundary and conversion tests
    - is_alert_needed()       — threshold comparison (Bug 1 pattern)
    - validate_sensor_reading() — type and range validation

Run with:
    pytest tests/ -v
    pytest tests/test_iot_utils.py -v --tb=short
"""
from __future__ import annotations

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Utility functions under test
# These live here for self-containment; in a larger project they would be in
# a shared iot_utils.py module and imported here.
# ─────────────────────────────────────────────────────────────────────────────
def celsius_to_fahrenheit(celsius: float) -> float:
    """Convert Celsius to Fahrenheit. Formula: F = (C × 9/5) + 32"""
    return round((celsius * 9 / 5) + 32, 1)


def is_alert_needed(temperature: float, threshold: float = 30.0) -> bool:
    """
    Return True if temperature meets or exceeds the threshold.

    Note: uses >= (not >) — an exact match at the threshold IS an alert.
    This explicitly fixes the Bug 1 (off-by-one operator) from Activity 2.
    """
    return temperature >= threshold


def validate_sensor_reading(reading) -> bool:
    """
    Return True if reading is a valid number between -50 and 150 (inclusive).

    Rejects None, strings, booleans, and out-of-range numerics.
    """
    if reading is None:
        return False
    if isinstance(reading, bool):   # bool is a subclass of int — reject explicitly
        return False
    if not isinstance(reading, (int, float)):
        return False
    return -50 <= reading <= 150


# ─────────────────────────────────────────────────────────────────────────────
# celsius_to_fahrenheit tests
# ─────────────────────────────────────────────────────────────────────────────
class TestCelsiusToFahrenheit:
    """Conversion tests at key reference points."""

    def test_celsius_to_fahrenheit_boiling_point_returns_212(self):
        """100°C (water boiling) must be 212°F."""
        assert celsius_to_fahrenheit(100) == 212.0

    def test_celsius_to_fahrenheit_freezing_point_returns_32(self):
        """0°C (water freezing) must be 32°F."""
        assert celsius_to_fahrenheit(0) == 32.0

    def test_celsius_to_fahrenheit_negative_40_equals_negative_40(self):
        """-40°C is the unique point where both scales agree."""
        assert celsius_to_fahrenheit(-40) == -40.0

    def test_celsius_to_fahrenheit_body_temperature_returns_98_6(self):
        """37°C (body temperature) must be 98.6°F."""
        assert celsius_to_fahrenheit(37) == 98.6

    def test_celsius_to_fahrenheit_machine_warning_threshold(self):
        """75°C (machine warning threshold from config) → 167°F."""
        assert celsius_to_fahrenheit(75) == 167.0

    def test_celsius_to_fahrenheit_machine_critical_threshold(self):
        """85°C (machine critical threshold from config) → 185°F."""
        assert celsius_to_fahrenheit(85) == 185.0


# ─────────────────────────────────────────────────────────────────────────────
# is_alert_needed tests
# ─────────────────────────────────────────────────────────────────────────────
class TestIsAlertNeeded:
    """Threshold comparison tests — explicitly validates Bug 1 fix (>= not >)."""

    def test_is_alert_needed_below_threshold_returns_false(self):
        """25.0°C with default threshold 30.0 — no alert."""
        assert is_alert_needed(25.0) is False

    def test_is_alert_needed_at_exactly_threshold_returns_true(self):
        """
        Exactly at threshold must trigger alert.
        This is the Bug 1 regression test — a '>' operator would fail here.
        """
        assert is_alert_needed(30.0) is True

    def test_is_alert_needed_above_threshold_returns_true(self):
        """Any value above threshold must return True."""
        assert is_alert_needed(35.0) is True

    def test_is_alert_needed_custom_threshold_triggers_alert(self):
        """25.0°C with custom threshold 20.0 — alert expected."""
        assert is_alert_needed(25.0, threshold=20.0) is True

    def test_is_alert_needed_custom_threshold_no_alert(self):
        """15.0°C with threshold 20.0 — no alert."""
        assert is_alert_needed(15.0, threshold=20.0) is False

    def test_is_alert_needed_at_machine_warning_threshold(self):
        """75.0°C at warning threshold must be True (>= operator)."""
        assert is_alert_needed(75.0, threshold=75.0) is True

    def test_is_alert_needed_at_machine_critical_threshold(self):
        """85.0°C at critical threshold must be True."""
        assert is_alert_needed(85.0, threshold=85.0) is True


# ─────────────────────────────────────────────────────────────────────────────
# validate_sensor_reading tests
# ─────────────────────────────────────────────────────────────────────────────
class TestValidateSensorReading:
    """Type and range boundary tests for sensor reading validation."""

    def test_validate_sensor_reading_none_returns_false(self):
        """None is not a valid sensor reading."""
        assert validate_sensor_reading(None) is False

    def test_validate_sensor_reading_valid_float_returns_true(self):
        """25.3°C is a valid reading."""
        assert validate_sensor_reading(25.3) is True

    def test_validate_sensor_reading_string_returns_false(self):
        """
        '25.3' as a string must be rejected.
        This covers Activity 1 Bug A — sensors must output numbers not strings.
        """
        assert validate_sensor_reading("25.3") is False

    def test_validate_sensor_reading_below_minimum_returns_false(self):
        """-51 is below the allowed minimum (-50)."""
        assert validate_sensor_reading(-51) is False

    def test_validate_sensor_reading_at_minimum_boundary_returns_true(self):
        """-50 is exactly the minimum — boundary inclusive."""
        assert validate_sensor_reading(-50) is True

    def test_validate_sensor_reading_above_maximum_returns_false(self):
        """151 is above the allowed maximum (150)."""
        assert validate_sensor_reading(151) is False

    def test_validate_sensor_reading_at_maximum_boundary_returns_true(self):
        """150 is exactly the maximum — boundary inclusive."""
        assert validate_sensor_reading(150) is True

    def test_validate_sensor_reading_integer_returns_true(self):
        """Integer 25 is a valid reading (int is a subtype of number)."""
        assert validate_sensor_reading(25) is True

    def test_validate_sensor_reading_boolean_returns_false(self):
        """
        Booleans must be rejected even though bool is a subclass of int.
        True (=1) or False (=0) are not valid sensor readings.
        """
        assert validate_sensor_reading(True) is False
        assert validate_sensor_reading(False) is False

    def test_validate_sensor_reading_zero_returns_true(self):
        """0 is a valid reading (within -50 to 150 range)."""
        assert validate_sensor_reading(0) is True

    def test_validate_sensor_reading_list_returns_false(self):
        """A list is not a valid reading type."""
        assert validate_sensor_reading([25.3]) is False
