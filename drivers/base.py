"""Abstract driver interface for all BMS controller types.

The main loop never imports a concrete driver — it uses load_driver() from
drivers/loader.py to get a BaseDriver instance based on config. This lets us
support both TrolMaster bridge mode and CultivAI native mode behind the same
API.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class SensorReading:
    """Unified sensor reading — same format regardless of driver."""
    temp_f: float
    rh_pct: float
    vpd_kpa: float
    co2_ppm: int
    light_ppfd: Optional[float] = None
    ph: Optional[float] = None
    ec: Optional[float] = None
    water_temp_f: Optional[float] = None
    timestamp: str = field(default_factory=_now_iso)


@dataclass
class RelayState:
    """State of a single relay / equipment channel."""
    relay_id: str
    name: str
    state: str
    device_type: str
    timestamp: str = field(default_factory=_now_iso)

    def __post_init__(self):
        if self.state not in ("on", "off"):
            raise ValueError(f"RelayState.state must be 'on' or 'off', got {self.state!r}")
        valid_types = {"hvac", "fan", "co2", "dehumidifier", "humidifier",
                       "irrigation", "light", "heater", "pump"}
        if self.device_type not in valid_types:
            raise ValueError(f"RelayState.device_type must be one of {valid_types}")


class BaseDriver(ABC):
    """Abstract driver — all controller types implement this.

    The main loop only calls these methods. Never imports a concrete driver.
    """

    driver_type: str = "base"

    @abstractmethod
    async def initialize(self) -> None:
        """Connect to hardware, verify communication."""

    @abstractmethod
    async def read_sensors(self, room_id: str) -> SensorReading:
        """Read all sensors for a room. Returns unified SensorReading."""

    @abstractmethod
    async def read_relays(self, room_id: str) -> list[RelayState]:
        """Read all relay/equipment states for a room."""

    @abstractmethod
    async def send_command(self, room_id: str, relay_id: str, state: str) -> bool:
        """Send a relay command. Returns True if acknowledged."""

    @abstractmethod
    async def get_setpoints(self, room_id: str) -> dict:
        """Read current setpoints/targets from the controller."""

    @abstractmethod
    async def shutdown(self) -> None:
        """Clean shutdown — close connections, safe relay states."""
