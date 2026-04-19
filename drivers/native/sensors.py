"""Native driver — direct-attached sensors via GPIO / I2C / 1-Wire.

GPIO pin assignments (Raspberry Pi 4, BCM numbering):
  DHT22 (temp/humidity)       GPIO4   (1-wire-ish, bit-banged)
  SCD30 (CO2 NDIR)            I2C bus 1 (SDA=GPIO2, SCL=GPIO3)
  DS18B20 (water temp)        GPIO17  (1-wire)
  pH analog (via MCP3008 ADC) SPI0 (MOSI=GPIO10, MISO=GPIO9, SCK=GPIO11,
                                    CE0=GPIO8) — pH on channel 0
  Light PPFD (analog)         MCP3008 channel 1

Hardware I/O is stubbed — real implementations will land when the Pi
arrives. PID (drivers/native/pid.py) and safety (drivers/native/safety.py)
are fully implemented because they're hardware-independent.
"""
from __future__ import annotations

import logging

from drivers.base import BaseDriver, RelayState, SensorReading

log = logging.getLogger(__name__)


class NativeDriver(BaseDriver):
    driver_type = "native"

    def __init__(self, config: dict):
        self.config = config
        self.rooms = {r["id"]: r for r in config.get("rooms", [])}

    async def initialize(self) -> None:
        # TODO: real hardware — import board, busio, adafruit_dht, etc.
        raise NotImplementedError(
            "NativeDriver.initialize: real Pi hardware not yet wired. "
            "Use driver=emulator_native to develop against a simulated Pi."
        )

    async def read_sensors(self, room_id: str) -> SensorReading:
        raise NotImplementedError(
            "NativeDriver.read_sensors: implement DHT22/SCD30/DS18B20/MCP3008 reads "
            "when Pi hardware is available. See module docstring for pin map."
        )

    async def read_relays(self, room_id: str) -> list[RelayState]:
        raise NotImplementedError(
            "NativeDriver.read_relays: implement GPIO read for 4-channel relay + SSR "
            "when Pi hardware is available. See drivers/native/relays.py for pin map."
        )

    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        raise NotImplementedError(
            "NativeDriver.send_command: implement GPIO write when Pi hardware is available."
        )

    async def get_setpoints(self, room_id: str) -> dict:
        room = self.rooms.get(room_id, {})
        return {
            "temp_f": room.get("temp_target_f", 75.0),
            "rh_pct": room.get("rh_target_pct", 55.0),
            "co2_ppm": room.get("co2_target_ppm", 1200),
        }

    async def shutdown(self) -> None:
        # TODO: GPIO.cleanup() once real hardware is wired
        log.info("NativeDriver shutdown (stub — no GPIO to release yet)")
