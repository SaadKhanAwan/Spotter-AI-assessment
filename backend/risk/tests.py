"""Unit tests for the risk engine.

Run with:

    .venv/bin/python manage.py test risk

Uses SimpleTestCase because the risk engine is pure Python (no database).
Every branch and every boundary value of the scored wind/load rules is
covered, plus the sensible rain/snow thresholds.
"""
from django.test import SimpleTestCase

from .engine import (
    HIGH,
    LOW,
    MODERATE,
    NO_TRAVEL,
    SEVERE,
    RISK_LEVELS,
    SEVERITY,
    severity_of,
    risk_level,
    rain_risk,
    snow_risk,
    wind_risk,
)


class RiskLevelOrderingTests(SimpleTestCase):
    """The numeric severity scale must be strictly increasing."""

    def test_risk_levels_ordered_low_to_no_travel(self):
        self.assertEqual(RISK_LEVELS, [LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL])

    def test_severity_values_increase(self):
        self.assertEqual(SEVERITY[LOW], 0)
        self.assertEqual(SEVERITY[MODERATE], 1)
        self.assertEqual(SEVERITY[HIGH], 2)
        self.assertEqual(SEVERITY[SEVERE], 3)
        self.assertEqual(SEVERITY[NO_TRAVEL], 4)

    def test_severity_of_returns_int(self):
        self.assertEqual(severity_of(SEVERE), 3)


class WindRiskTests(SimpleTestCase):
    """The scored wind + load rules, including boundary values."""

    # --- Rule 1: Wind >= 55 mph is always No Travel ------------------------
    def test_wind_55_or_more_is_no_travel_even_empty(self):
        self.assertEqual(wind_risk(55.0, 0), NO_TRAVEL)
        self.assertEqual(wind_risk(60.0, 0), NO_TRAVEL)
        self.assertEqual(wind_risk(80.0, 50_000), NO_TRAVEL)

    # --- Rule 2: Wind 45–54 AND load > 30,000 lb is No Travel --------------
    def test_wind_45_to_54_heavy_load_is_no_travel(self):
        self.assertEqual(wind_risk(45.0, 30_001), NO_TRAVEL)
        self.assertEqual(wind_risk(54.0, 30_001), NO_TRAVEL)

    def test_wind_45_to_54_load_exactly_30000_is_severe(self):
        # "over 30,000" is strict, so exactly 30,000 is NOT No Travel.
        self.assertEqual(wind_risk(45.0, 30_000), SEVERE)

    def test_wind_45_to_54_light_load_is_severe(self):
        self.assertEqual(wind_risk(45.0, 0), SEVERE)
        self.assertEqual(wind_risk(54.0, 20_000), SEVERE)

    # --- Rule 3: Wind 35–44 AND load > 40,000 lb is Severe -----------------
    def test_wind_35_to_44_very_heavy_load_is_severe(self):
        self.assertEqual(wind_risk(35.0, 40_001), SEVERE)
        self.assertEqual(wind_risk(44.0, 40_001), SEVERE)

    def test_wind_35_to_44_load_exactly_40000_is_high(self):
        # "over 40,000" is strict, so exactly 40,000 is NOT Severe.
        self.assertEqual(wind_risk(35.0, 40_000), HIGH)

    def test_wind_35_to_44_lighter_load_is_high(self):
        self.assertEqual(wind_risk(35.0, 0), HIGH)
        self.assertEqual(wind_risk(44.0, 30_000), HIGH)

    # --- Sensible lower wind tiers ----------------------------------------
    def test_wind_25_to_34_is_moderate(self):
        self.assertEqual(wind_risk(25.0, 0), MODERATE)
        self.assertEqual(wind_risk(34.0, 50_000), MODERATE)

    def test_wind_below_25_is_low(self):
        self.assertEqual(wind_risk(0.0, 0), LOW)
        self.assertEqual(wind_risk(24.9, 50_000), LOW)


class RainRiskTests(SimpleTestCase):
    def test_heavy_rain_is_severe(self):
        self.assertEqual(rain_risk(0.50), SEVERE)
        self.assertEqual(rain_risk(1.00), SEVERE)

    def test_moderate_rain_is_high(self):
        self.assertEqual(rain_risk(0.30), HIGH)
        self.assertEqual(rain_risk(0.49), HIGH)

    def test_light_rain_is_moderate(self):
        self.assertEqual(rain_risk(0.10), MODERATE)
        self.assertEqual(rain_risk(0.29), MODERATE)

    def test_no_rain_is_low(self):
        self.assertEqual(rain_risk(0.0), LOW)
        self.assertEqual(rain_risk(0.09), LOW)


class SnowRiskTests(SimpleTestCase):
    def test_heavy_snow_is_no_travel(self):
        self.assertEqual(snow_risk(0.50), NO_TRAVEL)
        self.assertEqual(snow_risk(1.00), NO_TRAVEL)

    def test_moderate_snow_is_severe(self):
        self.assertEqual(snow_risk(0.20), SEVERE)
        self.assertEqual(snow_risk(0.49), SEVERE)

    def test_light_snow_is_high(self):
        self.assertEqual(snow_risk(0.05), HIGH)
        self.assertEqual(snow_risk(0.19), HIGH)

    def test_trace_snow_is_moderate(self):
        self.assertEqual(snow_risk(0.01), MODERATE)
        self.assertEqual(snow_risk(0.04), MODERATE)

    def test_no_snow_is_low(self):
        self.assertEqual(snow_risk(0.0), LOW)
        self.assertEqual(snow_risk(0.009), LOW)


class RiskLevelCombinationTests(SimpleTestCase):
    """Overall risk = the worst of wind/load, rain, and snow."""

    def test_calm_weather_is_low(self):
        self.assertEqual(risk_level(5.0, 20_000, 0.0, 0.0), LOW)

    def test_rain_can_escalate_calm_wind(self):
        self.assertEqual(risk_level(5.0, 20_000, 0.6, 0.0), SEVERE)

    def test_snow_dominates_everything(self):
        self.assertEqual(risk_level(5.0, 20_000, 0.0, 0.8), NO_TRAVEL)

    def test_wind_no_travel_dominates_clear_weather(self):
        self.assertEqual(risk_level(60.0, 20_000, 0.0, 0.0), NO_TRAVEL)

    def test_worst_hazard_wins_over_mild_hazards(self):
        # High wind (High), light rain (Moderate), trace snow (Moderate) -> High
        self.assertEqual(risk_level(40.0, 20_000, 0.15, 0.02), HIGH)
