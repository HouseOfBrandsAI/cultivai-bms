"""Monitor tests — thresholds, drift detection, alert dedup/escalation."""
from __future__ import annotations

import time

from drivers.base import SensorReading
from monitors.alerts import AlertEngine
from monitors.drift import DriftMonitor, DriftRule
from monitors.thresholds import ThresholdChecker


# ---------- Threshold checker ----------

_RULES = {
    "room_types": {
        "veg": {
            "temp_f":  {"min": 72, "max": 82, "critical_min": 60, "critical_max": 95},
            "rh_pct":  {"min": 50, "max": 70, "critical_max": 85},
            "co2_ppm": {"min": 800, "max": 1500, "critical_max": 2000},
        }
    }
}


def test_threshold_within_bounds_no_alarm():
    chk = ThresholdChecker(_RULES)
    r = SensorReading(temp_f=78.0, rh_pct=60.0, vpd_kpa=1.0, co2_ppm=1200)
    assert chk.check(r, "veg") == []


def test_threshold_over_max_fires_warning():
    chk = ThresholdChecker(_RULES)
    r = SensorReading(temp_f=84.0, rh_pct=60.0, vpd_kpa=1.0, co2_ppm=1200)
    alarms = chk.check(r, "veg")
    codes = {a["code"] for a in alarms}
    assert "TEMP_HIGH" in codes
    assert all(a["severity"] == "warning" for a in alarms if a["code"] == "TEMP_HIGH")


def test_threshold_over_critical_fires_critical_not_warning():
    chk = ThresholdChecker(_RULES)
    r = SensorReading(temp_f=96.0, rh_pct=60.0, vpd_kpa=1.0, co2_ppm=1200)
    alarms = chk.check(r, "veg")
    codes = {a["code"]: a["severity"] for a in alarms}
    assert codes.get("TEMP_CRITICAL_HIGH") == "critical"
    # Should NOT also fire the warning-level alarm when critical is tripped.
    assert "TEMP_HIGH" not in codes


def test_threshold_under_critical_min_fires_critical_low():
    chk = ThresholdChecker(_RULES)
    r = SensorReading(temp_f=55.0, rh_pct=60.0, vpd_kpa=1.0, co2_ppm=1200)
    codes = {a["code"] for a in chk.check(r, "veg")}
    assert "TEMP_CRITICAL_LOW" in codes


def test_threshold_unknown_room_type_returns_empty():
    chk = ThresholdChecker(_RULES)
    r = SensorReading(temp_f=200.0, rh_pct=60.0, vpd_kpa=1.0, co2_ppm=1200)
    assert chk.check(r, "unknown") == []


# ---------- Drift monitor ----------

def _steady_readings(n: int, value: float = 70.0):
    return [
        SensorReading(temp_f=value, rh_pct=55.0, vpd_kpa=1.0, co2_ppm=1000)
        for _ in range(n)
    ]


def test_drift_steady_readings_no_alarm():
    dm = DriftMonitor(window=5, rules=(DriftRule("temp_f", 0.1, "TEMP_DRIFT", "°F"),))
    for r in _steady_readings(5):
        result = dm.check("veg-1", r)
    # Last call has a full window of identical readings — slope == 0.
    assert result == []


def test_drift_rising_trend_fires_alarm():
    dm = DriftMonitor(window=5, rules=(DriftRule("temp_f", 0.1, "TEMP_DRIFT", "°F"),))
    # Readings rise 2°F each, with real monotonic time gaps.
    for i in range(5):
        r = SensorReading(temp_f=70.0 + i * 2.0, rh_pct=55.0, vpd_kpa=1.0, co2_ppm=1000)
        dm.record("veg-1", r)
        time.sleep(0.01)

    # Replace the record_time-based history artifact: re-check against the
    # window we just built. Use the last reading so `check` sees it twice;
    # the slope should still be well above 0.1 °F / min.
    last = SensorReading(temp_f=78.0, rh_pct=55.0, vpd_kpa=1.0, co2_ppm=1000)
    dm._history["veg-1"].pop()
    alarms = dm.check("veg-1", last)
    assert alarms, "Expected drift alarm for clearly rising temp"
    assert alarms[0]["code"] == "TEMP_DRIFT"


def test_drift_window_not_full_returns_no_alarm():
    dm = DriftMonitor(window=10)
    r = SensorReading(temp_f=75.0, rh_pct=55.0, vpd_kpa=1.0, co2_ppm=1000)
    for _ in range(3):
        assert dm.check("veg-1", r) == []


# ---------- Alert engine ----------

def test_alert_engine_dedups_same_alarm_within_window():
    engine = AlertEngine(dedup_seconds=300, escalate_seconds=600)
    raw = [{"code": "TEMP_HIGH", "severity": "warning", "message": "hot"}]

    first = engine.ingest("veg-1", raw)
    second = engine.ingest("veg-1", raw)

    assert len(first) == 1
    assert len(second) == 0


def test_alert_engine_facility_rollup_fires_when_many_rooms_share():
    engine = AlertEngine(dedup_seconds=300, facility_threshold=3)
    raw = [{"code": "TEMP_HIGH", "severity": "warning", "message": "hot"}]

    engine.ingest("veg-1", raw)
    engine.ingest("veg-2", raw)
    out = engine.ingest("flower-1", raw)

    facility_codes = {a.code for a in out if a.facility_level}
    assert "FACILITY_TEMP_HIGH" in facility_codes


def test_alert_engine_escalates_lingering_warning():
    engine = AlertEngine(dedup_seconds=60, escalate_seconds=0)
    raw = [{"code": "VPD_DRIFT", "severity": "warning", "message": "creeping"}]

    engine.ingest("veg-1", raw)
    # Force escalation window: push first_seen back.
    key = ("veg-1", "VPD_DRIFT")
    engine._state.active[key].first_seen -= 10

    # Second ingest should escalate.
    out = engine.ingest("veg-1", raw)
    assert out, "Expected escalation to emit an alarm"
    assert out[0].severity == "high"
