"""Emulator tests — virtual TrolMaster ranges, VPD formula, scenario loader."""
from __future__ import annotations

import asyncio

import pytest

from emulator.launcher import EmulatorDriver
from emulator.scenarios import SCENARIOS, apply_scenario, heat_spike
from emulator.virtual_trolmaster import VirtualTrolmasterDriver
from emulator.vpd import calculate_vpd


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


@pytest.fixture
def facility_config():
    return {
        "facility_id": "test",
        "driver": "emulator_trolmaster",
        "rooms": [
            {"id": "veg-1", "type": "veg", "temp_target_f": 78, "rh_target_pct": 60, "co2_target_ppm": 1200},
            {"id": "flower-1", "type": "flower", "temp_target_f": 76, "rh_target_pct": 55, "co2_target_ppm": 1100},
        ],
    }


def test_vpd_known_values():
    # Sanity: 78°F / 60% RH → ~1.04 kPa (standard grow target).
    vpd = calculate_vpd(78.0, 60.0)
    assert 0.9 < vpd < 1.2


def test_vpd_cannot_be_negative():
    assert calculate_vpd(78.0, 100.0) == 0.0


def test_vpd_rises_as_rh_drops():
    hot_dry = calculate_vpd(78.0, 30.0)
    hot_humid = calculate_vpd(78.0, 80.0)
    assert hot_dry > hot_humid


def test_virtual_trolmaster_readings_in_range(facility_config):
    driver = VirtualTrolmasterDriver(facility_config)
    for _ in range(20):
        r = asyncio.get_event_loop().run_until_complete(driver.read_sensors("veg-1"))
        assert 60.0 <= r.temp_f <= 95.0
        assert 15.0 <= r.rh_pct <= 95.0
        assert 400 <= r.co2_ppm <= 2200
        assert r.vpd_kpa >= 0


def test_virtual_trolmaster_relays_match_device_types(facility_config):
    driver = VirtualTrolmasterDriver(facility_config)
    relays = _run(driver.read_relays("veg-1"))
    relay_ids = {r.relay_id for r in relays}
    assert {"hvac-1", "dehu-1", "co2-1", "fan-exh", "light-1"} <= relay_ids


def test_virtual_trolmaster_command_override(facility_config):
    driver = VirtualTrolmasterDriver(facility_config)
    ok = _run(driver.send_command("veg-1", "hvac-1", "on"))
    assert ok is True

    relays = _run(driver.read_relays("veg-1"))
    hvac = next(r for r in relays if r.relay_id == "hvac-1")
    assert hvac.state == "on"


def test_emulator_driver_dispatches_to_trolmaster(facility_config):
    d = EmulatorDriver(facility_config)
    assert d.driver_type == "emulator_trolmaster"


def test_emulator_driver_dispatches_to_native(facility_config):
    facility_config["driver"] = "emulator_native"
    d = EmulatorDriver(facility_config)
    assert d.driver_type == "emulator_native"


def test_scenario_loader_rejects_unknown():
    with pytest.raises(KeyError):
        apply_scenario("does_not_exist", None, 0.0)


def test_heat_spike_raises_temp_target_after_3h():
    driver = VirtualTrolmasterDriver({
        "rooms": [{"id": "veg-1", "type": "veg", "temp_target_f": 75.0}],
    })
    baseline = driver.rooms["veg-1"]["temp_target_f"]
    heat_spike(driver, elapsed=3 * 3600 + 30 * 60)  # 3h30m in
    assert driver.rooms["veg-1"]["temp_target_f"] > baseline + 10


def test_scenarios_registered():
    assert set(SCENARIOS) == {
        "normal_day", "heat_spike", "sensor_failure",
        "humidity_drift", "power_cycle",
    }
