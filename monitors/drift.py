"""Drift detection — catch slow parameter trends that thresholds miss.

Keeps a rolling window of the last N readings per room. For each metric,
computes the slope over the window. If the slope exceeds a rate limit for
long enough, fire a drift alarm (equipment degrading, reservoir slowly
emptying, etc.).

Window default: 30 readings (~5 min at 10s polling intervals).
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Deque

from drivers.base import SensorReading


@dataclass
class DriftRule:
    field: str
    rate_per_min: float      # Absolute rate. e.g. 0.05 = |slope| > 0.05 units/min.
    code_prefix: str
    unit: str


# Defaults — override by passing rules to DriftMonitor.
DEFAULT_RULES: tuple[DriftRule, ...] = (
    DriftRule("vpd_kpa", 0.05, "VPD_DRIFT", "kPa"),
    DriftRule("co2_ppm", 50.0, "CO2_DRIFT", "ppm"),
    DriftRule("temp_f", 1.0, "TEMP_DRIFT", "°F"),
    DriftRule("rh_pct", 2.0, "RH_DRIFT", "%"),
)


class DriftMonitor:
    def __init__(
        self,
        window: int = 30,
        rules: tuple[DriftRule, ...] = DEFAULT_RULES,
    ):
        if window < 3:
            raise ValueError("window must be >= 3")
        self.window = window
        self.rules = rules
        self._history: dict[str, Deque[tuple[float, SensorReading]]] = {}

    def record(self, room_id: str, reading: SensorReading) -> None:
        hist = self._history.setdefault(room_id, deque(maxlen=self.window))
        hist.append((time.monotonic(), reading))

    def check(self, room_id: str, reading: SensorReading) -> list[dict]:
        self.record(room_id, reading)
        hist = self._history[room_id]
        if len(hist) < self.window:
            return []

        alarms: list[dict] = []
        for rule in self.rules:
            slope = self._slope(hist, rule.field)
            if slope is None:
                continue
            rate_per_min = slope * 60.0
            if abs(rate_per_min) > rule.rate_per_min:
                direction = "rising" if rate_per_min > 0 else "falling"
                alarms.append({
                    "code": rule.code_prefix,
                    "severity": "warning",
                    "message": (
                        f"{rule.field} {direction} at {rate_per_min:+.2f} {rule.unit}/min "
                        f"(limit {rule.rate_per_min} {rule.unit}/min)"
                    ),
                })
        return alarms

    def reset(self, room_id: str | None = None) -> None:
        if room_id is None:
            self._history.clear()
        else:
            self._history.pop(room_id, None)

    @staticmethod
    def _slope(
        hist: Deque[tuple[float, SensorReading]], field: str
    ) -> float | None:
        # Least-squares slope of field vs time-in-seconds.
        xs: list[float] = []
        ys: list[float] = []
        t0 = hist[0][0]
        for t, r in hist:
            v = getattr(r, field, None)
            if v is None:
                continue
            xs.append(t - t0)
            ys.append(float(v))
        n = len(xs)
        if n < 3:
            return None
        mean_x = sum(xs) / n
        mean_y = sum(ys) / n
        num = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n))
        den = sum((xs[i] - mean_x) ** 2 for i in range(n))
        if den == 0:
            return None
        return num / den
