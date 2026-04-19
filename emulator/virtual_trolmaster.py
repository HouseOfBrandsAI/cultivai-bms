"""Virtual TrolMaster — simulates Hydro-X sensor readings + relay states.

Readings vary naturally (not flat values):
  * Temperature follows a sine wave ±3°F on a 24h cycle.
  * RH inversely correlates with temp, ±5%.
  * CO2 fluctuates based on a simulated injection cycle.
  * VPD is computed from temp/RH (real Magnus formula).
  * Light on/off based on schedule (18/6 veg, 12/12 flower).

Relay states reflect what a real TrolMaster would do: HVAC kicks on when
temp is high, dehumidifier runs when RH is high, CO2 solenoid opens when
CO2 drops below target.

Commands are accepted (for manual overrides in scenarios) and reflected in
subsequent readings.
"""
from __future__ import annotations

import math
import random
import time

from drivers.base import BaseDriver, RelayState, SensorReading
from emulator.vpd import calculate_vpd


class VirtualTrolmasterDriver(BaseDriver):
    driver_type = "emulator_trolmaster"

    def __init__(self, config: dict):
        self.config = config
        self.rooms = {r["id"]: dict(r) for r in config.get("rooms", [])}
        self._relay_overrides: dict[tuple[str, str], str] = {}
        self._t0 = time.monotonic()

    async def initialize(self) -> None:
        pass

    async def shutdown(self) -> None:
        pass

    def _elapsed_hours(self) -> float:
        return (time.monotonic() - self._t0) / 3600.0

    def _light_on(self, room: dict, hours: float) -> bool:
        room_type = room.get("type", "veg")
        photoperiod = 18.0 if room_type in ("veg", "clone") else 12.0
        cycle_pos = hours % 24.0
        return cycle_pos < photoperiod

    async def read_sensors(self, room_id: str) -> SensorReading:
        room = self.rooms[room_id]
        hours = self._elapsed_hours()

        temp_target = float(room.get("temp_target_f", 75.0))
        rh_target = float(room.get("rh_target_pct", 55.0))
        co2_target = float(room.get("co2_target_ppm", 1200))

        daynight = math.sin(2 * math.pi * hours / 24.0)
        temp_f = temp_target + 2.5 * daynight + random.uniform(-0.3, 0.3)

        # RH ticks down when temp ticks up — same moisture, warmer air.
        rh_pct = rh_target - 4.0 * daynight + random.uniform(-1.0, 1.0)
        rh_pct = max(15.0, min(95.0, rh_pct))

        # CO2 sawtooth: drops as plants consume, rebounds when injector fires.
        co2_phase = (hours * 4.0) % 1.0
        co2_ppm = int(co2_target - 150.0 * co2_phase + random.uniform(-20, 20))

        light_ppfd: float | None
        if self._light_on(room, hours):
            peak = 600.0 if room.get("type") == "veg" else 900.0
            light_ppfd = peak * (0.85 + 0.15 * random.random())
        else:
            light_ppfd = 0.0

        vpd = calculate_vpd(temp_f, rh_pct)

        return SensorReading(
            temp_f=round(temp_f, 1),
            rh_pct=round(rh_pct, 1),
            vpd_kpa=round(vpd, 2),
            co2_ppm=max(400, min(2200, co2_ppm)),
            light_ppfd=round(light_ppfd, 0) if light_ppfd is not None else None,
        )

    async def read_relays(self, room_id: str) -> list[RelayState]:
        room = self.rooms[room_id]
        reading = await self.read_sensors(room_id)
        hours = self._elapsed_hours()

        temp_target = float(room.get("temp_target_f", 75.0))
        rh_target = float(room.get("rh_target_pct", 55.0))
        co2_target = float(room.get("co2_target_ppm", 1200))

        wanted = {
            "hvac-1": "on" if reading.temp_f > temp_target + 0.5 else "off",
            "dehu-1": "on" if reading.rh_pct > rh_target + 3 else "off",
            "co2-1":  "on" if reading.co2_ppm < co2_target - 50 else "off",
            "fan-exh": "on",
            "light-1": "on" if self._light_on(room, hours) else "off",
        }
        dev_types = {
            "hvac-1": "hvac", "dehu-1": "dehumidifier", "co2-1": "co2",
            "fan-exh": "fan", "light-1": "light",
        }

        out: list[RelayState] = []
        for relay_id, state in wanted.items():
            override = self._relay_overrides.get((room_id, relay_id))
            if override:
                state = override
            out.append(RelayState(
                relay_id=relay_id,
                name=relay_id,
                state=state,
                device_type=dev_types[relay_id],
            ))
        return out

    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        if state not in ("on", "off"):
            return False
        self._relay_overrides[(room_id, relay_id)] = state
        return True

    async def get_setpoints(self, room_id: str) -> dict:
        room = self.rooms.get(room_id, {})
        return {
            "temp_f": room.get("temp_target_f"),
            "rh_pct": room.get("rh_target_pct"),
            "co2_ppm": room.get("co2_target_ppm"),
        }
