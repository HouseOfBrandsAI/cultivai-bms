"""Emergency shutdown logic — fully implemented.

The room edge controller is the final protection layer (per brain
architecture doc). These bounds run BEFORE any AI/backend command reaches a
relay. If a reading crosses a hard limit, safety forces equipment into a
known-safe state and fires a CRITICAL alarm.

Hardware-independent: each check returns (action_taken, alarm_dict | None).
The caller is responsible for actually driving the relays and publishing
the alarm.
"""
from __future__ import annotations

from typing import Optional

from drivers.base import SensorReading


def _alarm(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def check_temp_high(reading: SensorReading) -> tuple[bool, Optional[dict]]:
    if reading.temp_f > 95:
        return True, _alarm(
            "TEMP_CRITICAL_HIGH",
            "critical",
            f"Temperature {reading.temp_f}°F > 95°F — forcing HVAC ON, lights OFF",
        )
    return False, None


def check_temp_low(reading: SensorReading) -> tuple[bool, Optional[dict]]:
    if reading.temp_f < 50:
        return True, _alarm(
            "TEMP_HIGH_LOW",
            "high",
            f"Temperature {reading.temp_f}°F < 50°F — forcing heaters ON",
        )
    return False, None


def check_humidity_high(reading: SensorReading) -> tuple[bool, Optional[dict]]:
    if reading.rh_pct > 85:
        return True, _alarm(
            "RH_HIGH",
            "high",
            f"Humidity {reading.rh_pct}% > 85% — forcing dehumidifiers ON",
        )
    return False, None


def check_co2_critical(reading: SensorReading) -> tuple[bool, Optional[dict]]:
    if reading.co2_ppm > 2000:
        return True, _alarm(
            "CO2_CRITICAL",
            "critical",
            f"CO2 {reading.co2_ppm} ppm > 2000 — stopping injection, forcing ventilation ON",
        )
    return False, None


def run_all_checks(reading: SensorReading) -> list[dict]:
    """Run every safety check. Returns a list of alarms that fired."""
    alarms = []
    for check in (check_temp_high, check_temp_low, check_humidity_high, check_co2_critical):
        fired, alarm = check(reading)
        if fired and alarm:
            alarms.append(alarm)
    return alarms
