"""Native mode relay driver (4-channel relay board + SSR).

GPIO pin assignments (Raspberry Pi 4, BCM numbering):
  Relay 1 (HVAC stage 1)     GPIO5
  Relay 2 (HVAC stage 2)     GPIO6
  Relay 3 (dehumidifier)     GPIO13
  Relay 4 (CO2 solenoid)     GPIO19
  SSR 1   (exhaust fan PWM)  GPIO12 (hardware PWM pin)
  SSR 2   (light dim 0-10V)  GPIO18 (hardware PWM pin)

Hardware I/O is stubbed — wire RPi.GPIO calls when real Pi is available.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

# Pin map (BCM). Keep in sync with install docs and safety.py consumers.
PIN_HVAC_STAGE_1 = 5
PIN_HVAC_STAGE_2 = 6
PIN_DEHUMIDIFIER = 13
PIN_CO2_SOLENOID = 19
PIN_EXHAUST_PWM = 12
PIN_LIGHT_DIM_PWM = 18

RELAY_PINS = {
    "hvac-1": PIN_HVAC_STAGE_1,
    "hvac-2": PIN_HVAC_STAGE_2,
    "dehu-1": PIN_DEHUMIDIFIER,
    "co2-1": PIN_CO2_SOLENOID,
}


class RelayDriver:
    def __init__(self, config: dict):
        self.config = config
        self._initialized = False

    def initialize(self) -> None:
        # TODO: import RPi.GPIO, GPIO.setmode(GPIO.BCM), GPIO.setup each pin OUT
        raise NotImplementedError(
            "RelayDriver.initialize: wire RPi.GPIO when real Pi hardware is available."
        )

    def set_relay(self, relay_id: str, state: str) -> None:
        if relay_id not in RELAY_PINS:
            raise KeyError(f"Unknown relay_id {relay_id}. Known: {list(RELAY_PINS)}")
        raise NotImplementedError(
            f"RelayDriver.set_relay: GPIO write stub — would set {relay_id} to {state}"
        )

    def set_pwm(self, channel: str, duty_pct: float) -> None:
        raise NotImplementedError(
            f"RelayDriver.set_pwm: PWM stub — would set {channel} duty to {duty_pct}%"
        )

    def shutdown(self) -> None:
        # TODO: GPIO.cleanup()
        log.info("RelayDriver shutdown (stub)")
