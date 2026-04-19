"""TrolMaster Hydro-X Plus driver.

Bridge mode: Pi READS from TrolMaster (which stays in control of the room)
and publishes telemetry to MQTT. send_command() is a no-op in bridge mode —
commands must flow through TrolMaster's own interface, not around it.

Communication: HTTP API on the local network, typically port 80. Exact API
paths depend on firmware version; verify against real hardware.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import httpx

from drivers.base import BaseDriver, RelayState, SensorReading
from drivers.trolmaster.aqua_x import AquaXDriver
from drivers.trolmaster.discovery import discover_trolmaster

log = logging.getLogger(__name__)


class HydroXDriver(BaseDriver):
    driver_type = "trolmaster"

    def __init__(self, config: dict):
        self.config = config
        self.rooms = {r["id"]: r for r in config.get("rooms", [])}
        self.http: Optional[httpx.AsyncClient] = None
        self.aqua = AquaXDriver(config) if config.get("enable_aqua_x", True) else None

    async def initialize(self) -> None:
        self.http = httpx.AsyncClient(timeout=5.0)
        for room in self.rooms.values():
            ip = room.get("trolmaster_ip")
            if not ip:
                # TODO: verify with actual TrolMaster — run discovery for rooms without an IP
                found = await discover_trolmaster(self.http)
                log.warning("No trolmaster_ip for %s; discovery found %s", room["id"], found)
                continue
            try:
                r = await self.http.get(f"http://{ip}/")
                log.info("TrolMaster @ %s responded %s", ip, r.status_code)
            except Exception as e:
                log.error("TrolMaster @ %s unreachable: %s", ip, e)
        if self.aqua:
            await self.aqua.initialize()

    async def read_sensors(self, room_id: str) -> SensorReading:
        room = self.rooms.get(room_id)
        if not room:
            raise KeyError(f"Unknown room_id {room_id}")
        ip = room.get("trolmaster_ip")
        # TODO: verify with actual TrolMaster — these paths are placeholders
        r = await self.http.get(f"http://{ip}/api/readings")
        data = r.json()
        reading = SensorReading(
            temp_f=float(data.get("temperature", 0.0)),
            rh_pct=float(data.get("humidity", 0.0)),
            vpd_kpa=float(data.get("vpd", 0.0)),
            co2_ppm=int(data.get("co2", 0)),
            light_ppfd=data.get("light_level"),
        )
        if self.aqua:
            aqua_reading = await self.aqua.read_sensors(room_id)
            reading.ph = aqua_reading.ph
            reading.ec = aqua_reading.ec
            reading.water_temp_f = aqua_reading.water_temp_f
        return reading

    async def read_relays(self, room_id: str) -> list[RelayState]:
        room = self.rooms.get(room_id)
        if not room:
            raise KeyError(f"Unknown room_id {room_id}")
        ip = room.get("trolmaster_ip")
        # TODO: verify with actual TrolMaster — path and schema are placeholders
        r = await self.http.get(f"http://{ip}/api/equipment")
        items = r.json().get("equipment", [])
        relays = [
            RelayState(
                relay_id=item["id"],
                name=item.get("name", item["id"]),
                state="on" if item.get("active") else "off",
                device_type=item.get("type", "hvac"),
            )
            for item in items
        ]
        if self.aqua:
            relays.extend(await self.aqua.read_relays(room_id))
        return relays

    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        log.warning(
            "Bridge mode — commands go through TrolMaster, not CultivAI. "
            "Ignoring %s=%s in %s", relay_id, state, room_id,
        )
        return False

    async def get_setpoints(self, room_id: str) -> dict:
        room = self.rooms.get(room_id)
        if not room:
            raise KeyError(f"Unknown room_id {room_id}")
        ip = room.get("trolmaster_ip")
        # TODO: verify with actual TrolMaster
        r = await self.http.get(f"http://{ip}/api/setpoints")
        return r.json()

    async def shutdown(self) -> None:
        if self.aqua:
            await self.aqua.shutdown()
        if self.http:
            await self.http.aclose()
