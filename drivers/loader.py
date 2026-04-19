"""Driver factory — returns the right BaseDriver for a given config."""
from drivers.base import BaseDriver


def load_driver(config: dict) -> BaseDriver:
    """Load the driver named in config["driver"].

    Supported values:
      - "trolmaster"          — TrolMaster Hydro-X Plus + Aqua-X via HTTP/Modbus
      - "native"              — CultivAI native Pi (GPIO, PID loops, relays)
      - "emulator_trolmaster" — virtual TrolMaster
      - "emulator_native"     — virtual native with simulated PID
    """
    driver_type = config.get("driver", "trolmaster")

    if driver_type == "trolmaster":
        from drivers.trolmaster.hydro_x import HydroXDriver
        return HydroXDriver(config)
    if driver_type == "native":
        from drivers.native.sensors import NativeDriver
        return NativeDriver(config)
    if driver_type.startswith("emulator_"):
        from emulator.launcher import EmulatorDriver
        return EmulatorDriver(config)
    raise ValueError(f"Unknown driver type: {driver_type!r}")
