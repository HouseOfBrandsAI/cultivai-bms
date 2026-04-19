"""EmulatorDriver — dispatch to virtual TrolMaster or virtual native.

Exposes a single BaseDriver that main.py can treat exactly like any other
driver. Config key `driver` picks flavor:
  * emulator_trolmaster → VirtualTrolmasterDriver
  * emulator_native     → VirtualNativeDriver

Multi-room is free: all per-room state lives on the underlying virtual
driver, which iterates over config.rooms on demand.
"""
from __future__ import annotations

from drivers.base import BaseDriver, RelayState, SensorReading
from emulator.virtual_native import VirtualNativeDriver
from emulator.virtual_trolmaster import VirtualTrolmasterDriver


class EmulatorDriver(BaseDriver):
    driver_type = "emulator"

    def __init__(self, config: dict):
        flavor = config.get("driver", "emulator_trolmaster")
        if flavor == "emulator_native":
            self._inner: BaseDriver = VirtualNativeDriver(config)
        else:
            self._inner = VirtualTrolmasterDriver(config)
        self.driver_type = self._inner.driver_type

    async def initialize(self) -> None:
        await self._inner.initialize()

    async def shutdown(self) -> None:
        await self._inner.shutdown()

    async def read_sensors(self, room_id: str) -> SensorReading:
        return await self._inner.read_sensors(room_id)

    async def read_relays(self, room_id: str) -> list[RelayState]:
        return await self._inner.read_relays(room_id)

    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        return await self._inner.send_command(room_id, relay_id, state)

    async def get_setpoints(self, room_id: str) -> dict:
        return await self._inner.get_setpoints(room_id)
