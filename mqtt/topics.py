"""CultivAI MQTT topic namespace.

Hierarchy:
  cultivai/{facility_id}/{room_id}/telemetry/climate
  cultivai/{facility_id}/{room_id}/relay/{relay_id}/status
  cultivai/{facility_id}/{room_id}/alarm
  cultivai/{facility_id}/{room_id}/heartbeat
  cultivai/{facility_id}/{room_id}/desired_state/climate   (subscribe)
  cultivai/{facility_id}/{room_id}/command/{device_id}     (subscribe)
"""
from __future__ import annotations

TOPIC_PREFIX = "cultivai"


def telemetry_topic(facility_id: str, room_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/{room_id}/telemetry/climate"


def relay_status_topic(facility_id: str, room_id: str, relay_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/{room_id}/relay/{relay_id}/status"


def alarm_topic(facility_id: str, room_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/{room_id}/alarm"


def heartbeat_topic(facility_id: str, room_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/{room_id}/heartbeat"


def desired_state_topic(facility_id: str, room_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/{room_id}/desired_state/climate"


def command_topic(facility_id: str, room_id: str, device_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/{room_id}/command/{device_id}"


def desired_state_wildcard(facility_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/+/desired_state/climate"


def command_wildcard(facility_id: str) -> str:
    return f"{TOPIC_PREFIX}/{facility_id}/+/command/+"
