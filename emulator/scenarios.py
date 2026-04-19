"""Canned scenarios for emulator dev — exercise alerts + monitors without
waiting for the real world to break.

Usage:
    python main.py --emulator --scenario heat_spike

Each scenario is a callable(driver, elapsed_seconds) that mutates the
driver's internal state to produce the desired pathology.
"""
from __future__ import annotations

import math
from typing import Callable

Scenario = Callable[[object, float], None]


def _bump_room_field(driver, room_id: str, field: str, delta: float) -> None:
    # VirtualTrolmasterDriver stores per-room dict; mutate target so generated
    # readings track the new target.
    room = getattr(driver, "rooms", {}).get(room_id)
    if not room:
        return
    room[field] = room.get(field, 0.0) + delta


def normal_day(driver, elapsed: float) -> None:
    return


def heat_spike(driver, elapsed: float) -> None:
    # After 3 hours, temp climbs to 92°F linearly over 30 min.
    if elapsed < 3 * 3600:
        return
    t = min(1.0, (elapsed - 3 * 3600) / (30 * 60))
    for room_id in list(getattr(driver, "rooms", {}).keys()):
        room = driver.rooms[room_id]
        base = room.get("_baseline_temp")
        if base is None:
            room["_baseline_temp"] = room.get("temp_target_f", 75.0)
            base = room["_baseline_temp"]
        room["temp_target_f"] = base + t * 17.0  # 75 → 92


def sensor_failure(driver, elapsed: float) -> None:
    # After 10 min, CO2 returns NaN → heartbeat goes to "fault".
    if elapsed < 10 * 60:
        return
    for room in getattr(driver, "rooms", {}).values():
        room["_co2_broken"] = True


def humidity_drift(driver, elapsed: float) -> None:
    # Dehumidifier degrades: RH target rises 0.5%/hour, so generated RH climbs.
    hours = elapsed / 3600.0
    for room in getattr(driver, "rooms", {}).values():
        base = room.get("_baseline_rh")
        if base is None:
            room["_baseline_rh"] = room.get("rh_target_pct", 55.0)
            base = room["_baseline_rh"]
        room["rh_target_pct"] = base + 0.5 * hours


def power_cycle(driver, elapsed: float) -> None:
    # For a 2-minute window starting at t=5min, all sensors "offline":
    # reflected by setting targets to NaN-ish sentinel. Drivers can observe
    # room.get("_offline") if they want to return last-known / no data.
    start = 5 * 60
    end = start + 2 * 60
    offline = start <= elapsed <= end
    for room in getattr(driver, "rooms", {}).values():
        room["_offline"] = offline


SCENARIOS: dict[str, Scenario] = {
    "normal_day": normal_day,
    "heat_spike": heat_spike,
    "sensor_failure": sensor_failure,
    "humidity_drift": humidity_drift,
    "power_cycle": power_cycle,
}


def apply_scenario(name: str, driver, elapsed: float) -> None:
    fn = SCENARIOS.get(name)
    if fn is None:
        raise KeyError(f"unknown scenario {name!r}; available: {sorted(SCENARIOS)}")
    fn(driver, elapsed)
