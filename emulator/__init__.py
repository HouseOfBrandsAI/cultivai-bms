"""Dev-time emulator — virtual TrolMaster + native drivers with scenarios.

Use from main.py: `python main.py --emulator` or driver=emulator_trolmaster.
Runs entirely in-process; no real network/MQTT calls to TrolMaster.
"""
from emulator.launcher import EmulatorDriver
from emulator.scenarios import SCENARIOS, apply_scenario

__all__ = ["EmulatorDriver", "SCENARIOS", "apply_scenario"]
