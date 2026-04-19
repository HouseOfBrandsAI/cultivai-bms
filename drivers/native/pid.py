"""PID controller — fully implemented, hardware-independent.

Standard parallel-form PID with output clamping and integral anti-windup.
Used by native mode to drive relays/SSRs based on sensor deviation from
setpoint.
"""
from __future__ import annotations


class PIDController:
    def __init__(
        self,
        kp: float,
        ki: float,
        kd: float,
        output_min: float = 0.0,
        output_max: float = 100.0,
    ):
        if output_min >= output_max:
            raise ValueError("output_min must be < output_max")
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.output_min = output_min
        self.output_max = output_max
        self._integral = 0.0
        self._last_error: float | None = None

    def compute(self, setpoint: float, measured: float, dt: float) -> float:
        if dt <= 0:
            raise ValueError("dt must be > 0")

        error = setpoint - measured
        p = self.kp * error

        self._integral += error * dt
        i = self.ki * self._integral

        d = 0.0
        if self._last_error is not None:
            d = self.kd * (error - self._last_error) / dt
        self._last_error = error

        raw = p + i + d
        clamped = max(self.output_min, min(self.output_max, raw))

        # Anti-windup: if output is clamped, undo the integral bump that
        # pushed it over the edge so ki doesn't keep growing while saturated.
        if clamped != raw and self.ki != 0:
            self._integral -= error * dt

        return clamped

    def reset(self) -> None:
        self._integral = 0.0
        self._last_error = None
