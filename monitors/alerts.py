"""Alert engine — deduplication, escalation, cross-room comparison.

Rules (configurable):
  - DEDUP_SECONDS: don't re-fire the same (room, code) within this window.
  - ESCALATE_SECONDS: warning alarms unresolved for this long escalate to high.
  - FACILITY_THRESHOLD: if N+ rooms show the same code, emit a facility-level
    alert in addition to the per-room ones.
  - HISTORY_LIMIT: last N alarms kept in memory (backend persists via MQTT).
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Optional

DEDUP_SECONDS = 300       # 5 min
ESCALATE_SECONDS = 600    # 10 min
FACILITY_THRESHOLD = 3
HISTORY_LIMIT = 100

SEVERITY_ORDER = {"info": 0, "warning": 1, "high": 2, "critical": 3}


@dataclass
class Alarm:
    room_id: str
    code: str
    severity: str
    message: str
    first_seen: float
    last_seen: float
    facility_level: bool = False


@dataclass
class _State:
    history: Deque[Alarm] = field(default_factory=lambda: deque(maxlen=HISTORY_LIMIT))
    # key -> alarm, where key is (room_id, code)
    active: dict[tuple[str, str], Alarm] = field(default_factory=dict)


class AlertEngine:
    def __init__(
        self,
        dedup_seconds: float = DEDUP_SECONDS,
        escalate_seconds: float = ESCALATE_SECONDS,
        facility_threshold: int = FACILITY_THRESHOLD,
    ):
        self.dedup_seconds = dedup_seconds
        self.escalate_seconds = escalate_seconds
        self.facility_threshold = facility_threshold
        self._state = _State()

    def ingest(self, room_id: str, raw_alarms: list[dict]) -> list[Alarm]:
        """Process raw alarm dicts from checkers. Return alarms that should fire now."""
        out: list[Alarm] = []
        now = time.monotonic()
        for raw in raw_alarms:
            alarm = self._apply(room_id, raw, now)
            if alarm:
                out.append(alarm)
        out.extend(self._facility_rollup(now))
        return out

    def _apply(self, room_id: str, raw: dict, now: float) -> Optional[Alarm]:
        code = raw["code"]
        severity = raw.get("severity", "warning")
        message = raw.get("message", "")
        key = (room_id, code)

        existing = self._state.active.get(key)
        if existing:
            existing.last_seen = now
            # Escalate lingering warnings.
            if (
                existing.severity == "warning"
                and now - existing.first_seen >= self.escalate_seconds
            ):
                existing.severity = "high"
                existing.message = f"[escalated] {message}"
                self._state.history.append(existing)
                return existing
            # Dedup: swallow repeats within the window.
            if now - existing.first_seen < self.dedup_seconds:
                return None

        alarm = Alarm(
            room_id=room_id,
            code=code,
            severity=severity,
            message=message,
            first_seen=now,
            last_seen=now,
        )
        self._state.active[key] = alarm
        self._state.history.append(alarm)
        return alarm

    def _facility_rollup(self, now: float) -> list[Alarm]:
        # Group active alarms by code; if >= threshold rooms share one, emit a
        # facility-level roll-up (deduped the same way as room alarms).
        by_code: dict[str, list[Alarm]] = {}
        for (_room, code), alarm in self._state.active.items():
            if now - alarm.last_seen > self.dedup_seconds:
                continue
            by_code.setdefault(code, []).append(alarm)

        out: list[Alarm] = []
        for code, alarms in by_code.items():
            if len(alarms) < self.facility_threshold:
                continue
            key = ("_facility", code)
            existing = self._state.active.get(key)
            if existing and now - existing.first_seen < self.dedup_seconds:
                continue
            rooms = ", ".join(sorted(a.room_id for a in alarms))
            rollup = Alarm(
                room_id="_facility",
                code=f"FACILITY_{code}",
                severity="high",
                message=f"{len(alarms)} rooms share {code}: {rooms}",
                first_seen=now,
                last_seen=now,
                facility_level=True,
            )
            self._state.active[key] = rollup
            self._state.history.append(rollup)
            out.append(rollup)
        return out

    def clear(self, room_id: str, code: str) -> None:
        self._state.active.pop((room_id, code), None)

    def history(self) -> list[Alarm]:
        return list(self._state.history)
