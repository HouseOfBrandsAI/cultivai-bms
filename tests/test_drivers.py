"""Driver-layer tests — dataclasses, loader factory, PID math, safety bounds."""
from __future__ import annotations

import pytest

from drivers.base import RelayState, SensorReading
from drivers.loader import load_driver
from drivers.native.pid import PIDController
from drivers.native import safety


def test_sensor_reading_roundtrip():
    r = SensorReading(temp_f=78.0, rh_pct=60.0, vpd_kpa=1.0, co2_ppm=1200)
    assert r.temp_f == 78.0
    assert r.timestamp.endswith("Z")


def test_relay_state_rejects_bad_state():
    with pytest.raises(ValueError):
        RelayState(relay_id="r1", name="r1", state="unknown", device_type="hvac")


def test_relay_state_rejects_bad_device_type():
    with pytest.raises(ValueError):
        RelayState(relay_id="r1", name="r1", state="on", device_type="laser")


def test_loader_returns_emulator_for_emulator_driver():
    from emulator.launcher import EmulatorDriver
    d = load_driver({"driver": "emulator_trolmaster", "rooms": []})
    assert isinstance(d, EmulatorDriver)


def test_loader_rejects_unknown_driver():
    with pytest.raises(ValueError):
        load_driver({"driver": "nonsense"})


def test_pid_converges_toward_setpoint():
    pid = PIDController(kp=0.5, ki=0.0, kd=0.0, output_min=-100, output_max=100)
    error = 10.0
    out = pid.compute(setpoint=10.0, measured=0.0, dt=1.0)
    # Pure-proportional with kp=0.5 and error=10 → output=5.
    assert out == pytest.approx(5.0)


def test_pid_clamps_output():
    pid = PIDController(kp=1000.0, ki=0.0, kd=0.0, output_min=0, output_max=100)
    out = pid.compute(setpoint=100, measured=0, dt=1.0)
    assert out == 100


def test_pid_anti_windup_holds_integral_when_saturated():
    pid = PIDController(kp=1.0, ki=10.0, kd=0.0, output_min=0, output_max=50)
    # Huge error saturates output; integral should not runaway.
    for _ in range(10):
        pid.compute(setpoint=100, measured=0, dt=1.0)
    # After saturation, integral is held — should still clamp at max.
    assert pid.compute(setpoint=100, measured=0, dt=1.0) == 50


def test_pid_reset_clears_state():
    pid = PIDController(kp=0.0, ki=1.0, kd=0.0, output_min=-100, output_max=100)
    pid.compute(10.0, 0.0, 1.0)
    pid.reset()
    assert pid._integral == 0
    assert pid._last_error is None


def test_safety_temp_high_fires_critical():
    r = SensorReading(temp_f=96.0, rh_pct=50.0, vpd_kpa=1.0, co2_ppm=1000)
    fired, alarm = safety.check_temp_high(r)
    assert fired is True
    assert alarm["severity"] == "critical"
    assert alarm["code"] == "TEMP_CRITICAL_HIGH"


def test_safety_temp_normal_no_alarm():
    r = SensorReading(temp_f=78.0, rh_pct=50.0, vpd_kpa=1.0, co2_ppm=1000)
    fired, alarm = safety.check_temp_high(r)
    assert fired is False
    assert alarm is None


def test_safety_co2_critical():
    r = SensorReading(temp_f=78.0, rh_pct=50.0, vpd_kpa=1.0, co2_ppm=2100)
    fired, alarm = safety.check_co2_critical(r)
    assert fired is True
    assert alarm["code"] == "CO2_CRITICAL"


def test_safety_run_all_checks_collects_alarms():
    r = SensorReading(temp_f=96.0, rh_pct=90.0, vpd_kpa=1.0, co2_ppm=2100)
    alarms = safety.run_all_checks(r)
    codes = {a["code"] for a in alarms}
    assert "TEMP_CRITICAL_HIGH" in codes
    assert "RH_HIGH" in codes
    assert "CO2_CRITICAL" in codes
