"""Virtual native driver — same physics as virtual TrolMaster, but drives
relays from a real PID loop instead of threshold rules. Shows how native
mode would behave with real hardware.
"""
from __future__ import annotations

import time

from drivers.base import BaseDriver, RelayState, SensorReading
from drivers.native.pid import PIDController
from emulator.vpd import calculate_vpd


class _RoomSim:
    """Tiny first-order thermal / humidity / CO2 model for native-mode dev."""

    def __init__(self, room: dict):
        self.temp_f = float(room.get("temp_target_f", 75.0))
        self.rh_pct = float(room.get("rh_target_pct", 55.0))
        self.co2_ppm = float(room.get("co2_target_ppm", 1200))
        self.last_t = time.monotonic()

    def step(self, hvac: float, dehu: float, co2: float) -> None:
        now = time.monotonic()
        dt = max(0.1, now - self.last_t)
        self.last_t = now

        # Ambient drift toward 85°F / 70% RH / 450 ppm; actuators counteract.
        self.temp_f += (85.0 - self.temp_f) * 0.01 * dt - hvac * 0.002 * dt
        self.rh_pct += (70.0 - self.rh_pct) * 0.01 * dt - dehu * 0.003 * dt
        self.co2_ppm += (450.0 - self.co2_ppm) * 0.001 * dt + co2 * 0.5 * dt

        self.rh_pct = max(15.0, min(95.0, self.rh_pct))
        self.co2_ppm = max(400.0, min(2200.0, self.co2_ppm))


class VirtualNativeDriver(BaseDriver):
    driver_type = "emulator_native"

    def __init__(self, config: dict):
        self.config = config
        self.rooms = {r["id"]: dict(r) for r in config.get("rooms", [])}
        self._sims: dict[str, _RoomSim] = {}
        self._pids: dict[str, dict[str, PIDController]] = {}

    async def initialize(self) -> None:
        for room_id, room in self.rooms.items():
            self._sims[room_id] = _RoomSim(room)
            self._pids[room_id] = {
                "temp": PIDController(kp=4.0, ki=0.1, kd=0.5),
                "rh":   PIDController(kp=3.0, ki=0.1, kd=0.3),
                "co2":  PIDController(kp=0.05, ki=0.002, kd=0.0),
            }

    async def shutdown(self) -> None:
        pass

    async def read_sensors(self, room_id: str) -> SensorReading:
        sim = self._sims[room_id]
        room = self.rooms[room_id]
        dt = max(0.1, time.monotonic() - sim.last_t)

        # Run PIDs off current state; actuator outputs feed sim.step.
        pids = self._pids[room_id]
        hvac = pids["temp"].compute(float(room.get("temp_target_f", 75.0)), sim.temp_f, dt)
        dehu = pids["rh"].compute(float(room.get("rh_target_pct", 55.0)), sim.rh_pct, dt)
        co2  = pids["co2"].compute(float(room.get("co2_target_ppm", 1200)), sim.co2_ppm, dt)

        sim.step(hvac, dehu, co2)

        return SensorReading(
            temp_f=round(sim.temp_f, 1),
            rh_pct=round(sim.rh_pct, 1),
            vpd_kpa=round(calculate_vpd(sim.temp_f, sim.rh_pct), 2),
            co2_ppm=int(sim.co2_ppm),
        )

    async def read_relays(self, room_id: str) -> list[RelayState]:
        sim = self._sims[room_id]
        room = self.rooms[room_id]

        temp_target = float(room.get("temp_target_f", 75.0))
        rh_target = float(room.get("rh_target_pct", 55.0))
        co2_target = float(room.get("co2_target_ppm", 1200))

        return [
            RelayState("hvac-1", "hvac-1",
                       "on" if sim.temp_f > temp_target + 0.5 else "off", "hvac"),
            RelayState("dehu-1", "dehu-1",
                       "on" if sim.rh_pct > rh_target + 2 else "off", "dehumidifier"),
            RelayState("co2-1", "co2-1",
                       "on" if sim.co2_ppm < co2_target - 50 else "off", "co2"),
        ]

    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        return True

    async def get_setpoints(self, room_id: str) -> dict:
        room = self.rooms.get(room_id, {})
        return {
            "temp_f": room.get("temp_target_f"),
            "rh_pct": room.get("rh_target_pct"),
            "co2_ppm": room.get("co2_target_ppm"),
        }
