"""TrolMaster Aqua-X driver (irrigation / fertigation).

Polled alongside the Hydro-X driver — the main loop asks for a single
SensorReading per room, and HydroXDriver.read_sensors stitches in pH / EC /
water temp from this driver.
"""
from __future__ import annotations

import logging
from typing import Optional

import httpx

from drivers.base import BaseDriver, RelayState, SensorReading

log = logging.getLogger(__name__)


class AquaXDriver(BaseDriver):
    driver_type = "trolmaster_aqua"

    def __init__(self, config: dict):
        self.config = config
        self.rooms = {r["id"]: r for r in config.get("rooms", [])}
        self.http: Optional[httpx.AsyncClient] = None

    async def initialize(self) -> None:
        self.http = httpx.AsyncClient(timeout=5.0)

    async def read_sensors(self, room_id: str) -> SensorReading:
        room = self.rooms.get(room_id, {})
        ip = room.get("aqua_x_ip") or room.get("trolmaster_ip")
        if not ip:
            return SensorReading(
                temp_f=0.0, rh_pct=0.0, vpd_kpa=0.0, co2_ppm=0,
                ph=None, ec=None, water_temp_f=None,
            )
        try:
            # TODO: verify with actual TrolMaster Aqua-X
            r = await self.http.get(f"http://{ip}/api/aqua/readings")
            data = r.json()
            return SensorReading(
                temp_f=0.0, rh_pct=0.0, vpd_kpa=0.0, co2_ppm=0,
                ph=data.get("ph"),
                ec=data.get("ec"),
                water_temp_f=data.get("water_temp_f"),
            )
        except Exception as e:
            log.warning("Aqua-X read failed for %s: %s", room_id, e)
            return SensorReading(
                temp_f=0.0, rh_pct=0.0, vpd_kpa=0.0, co2_ppm=0,
                ph=None, ec=None, water_temp_f=None,
            )

    async def read_relays(self, room_id: str) -> list[RelayState]:
        room = self.rooms.get(room_id, {})
        ip = room.get("aqua_x_ip") or room.get("trolmaster_ip")
        if not ip:
            return []
        try:
            # TODO: verify with actual TrolMaster Aqua-X
            r = await self.http.get(f"http://{ip}/api/aqua/equipment")
            items = r.json().get("equipment", [])
            return [
                RelayState(
                    relay_id=item["id"],
                    name=item.get("name", item["id"]),
                    state="on" if item.get("active") else "off",
                    device_type=item.get("type", "irrigation"),
                )
                for item in items
            ]
        except Exception as e:
            log.warning("Aqua-X relay read failed for %s: %s", room_id, e)
            return []

    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        log.warning("Bridge mode — Aqua-X commands not sent from CultivAI")
        return False

    async def get_setpoints(self, room_id: str) -> dict:
        return {}

    async def shutdown(self) -> None:
        if self.http:
            await self.http.aclose()
