"""High-level publish methods for telemetry / relays / alarms / heartbeats.

Serializes dataclasses + alarm dicts to JSON with an ISO 8601 timestamp
and hands off to MQTTClient with the right QoS per kind.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from drivers.base import RelayState, SensorReading
from mqtt import topics
from mqtt.client import MQTTClient


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _serialize(obj: Any) -> str:
    if hasattr(obj, "__dataclass_fields__"):
        data = asdict(obj)
    else:
        data = obj
    return json.dumps(data, default=str, separators=(",", ":"))


class Publisher:
    def __init__(self, client: MQTTClient, facility_id: str):
        self.client = client
        self.facility_id = facility_id

    def publish_telemetry(self, room_id: str, reading: SensorReading) -> None:
        topic = topics.telemetry_topic(self.facility_id, room_id)
        self.client.publish(topic, _serialize(reading), qos=self.client.qos_for("telemetry"))

    def publish_relay_status(self, room_id: str, relay: RelayState) -> None:
        topic = topics.relay_status_topic(self.facility_id, room_id, relay.relay_id)
        self.client.publish(topic, _serialize(relay), qos=self.client.qos_for("telemetry"))

    def publish_alarm(self, room_id: str, code: str, severity: str, message: str) -> None:
        topic = topics.alarm_topic(self.facility_id, room_id)
        payload = {
            "code": code,
            "severity": severity,
            "message": message,
            "timestamp": _now_iso(),
        }
        self.client.publish(topic, _serialize(payload), qos=self.client.qos_for("alarms"))

    def publish_heartbeat(self, room_id: str, status: str = "ok") -> None:
        if status not in ("ok", "fault"):
            raise ValueError(f"heartbeat status must be 'ok' or 'fault', got {status!r}")
        topic = topics.heartbeat_topic(self.facility_id, room_id)
        payload = {"status": status, "timestamp": _now_iso()}
        self.client.publish(topic, _serialize(payload), qos=self.client.qos_for("heartbeat"))
