"""Threshold checker — catch readings outside room-type bounds.

Loads a per-room-type threshold map from config/thresholds.yaml and emits
alarm dicts (code, severity, message) when a reading crosses min/max or
critical_min/critical_max. Hardware-independent; tested directly.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import yaml

from drivers.base import SensorReading

log = logging.getLogger(__name__)


def load_thresholds(path: str | Path = "config/thresholds.yaml") -> dict:
    p = Path(path)
    if not p.exists():
        log.warning("Thresholds file %s not found — using empty map", p)
        return {"room_types": {}}
    with p.open() as f:
        return yaml.safe_load(f) or {"room_types": {}}


def _alarm(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


# Fields on SensorReading that get threshold-checked + the alarm code prefix.
_FIELDS = [
    ("temp_f", "TEMP", "°F"),
    ("rh_pct", "RH", "%"),
    ("co2_ppm", "CO2", "ppm"),
    ("vpd_kpa", "VPD", "kPa"),
    ("light_ppfd", "LIGHT", "PPFD"),
]


class ThresholdChecker:
    def __init__(self, thresholds: Optional[dict] = None):
        self.thresholds = thresholds or {"room_types": {}}

    def check(self, reading: SensorReading, room_type: str) -> list[dict]:
        alarms: list[dict] = []
        rules: dict[str, Any] = (
            self.thresholds.get("room_types", {}).get(room_type, {})
        )
        for field, code_prefix, unit in _FIELDS:
            value = getattr(reading, field, None)
            if value is None:
                continue
            rule = rules.get(field)
            if not rule:
                continue
            alarms.extend(self._eval_rule(code_prefix, field, unit, value, rule))
        return alarms

    def _eval_rule(
        self, code_prefix: str, field: str, unit: str, value: float, rule: dict
    ) -> list[dict]:
        out: list[dict] = []
        crit_max = rule.get("critical_max")
        crit_min = rule.get("critical_min")
        hi = rule.get("max")
        lo = rule.get("min")

        if crit_max is not None and value > crit_max:
            out.append(_alarm(
                f"{code_prefix}_CRITICAL_HIGH", "critical",
                f"{field} {value} {unit} > critical_max {crit_max}",
            ))
        elif hi is not None and value > hi:
            out.append(_alarm(
                f"{code_prefix}_HIGH", "warning",
                f"{field} {value} {unit} > max {hi}",
            ))

        if crit_min is not None and value < crit_min:
            out.append(_alarm(
                f"{code_prefix}_CRITICAL_LOW", "critical",
                f"{field} {value} {unit} < critical_min {crit_min}",
            ))
        elif lo is not None and value < lo:
            out.append(_alarm(
                f"{code_prefix}_LOW", "warning",
                f"{field} {value} {unit} < min {lo}",
            ))
        return out
