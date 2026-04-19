"""CultivAI BMS driver layer.

All controller types (TrolMaster, CultivAI native, emulator) implement the
BaseDriver interface. The main loop only calls BaseDriver methods, so
swapping drivers is a config change, not a code change.
"""
from drivers.base import BaseDriver, SensorReading, RelayState

__all__ = ["BaseDriver", "SensorReading", "RelayState"]
