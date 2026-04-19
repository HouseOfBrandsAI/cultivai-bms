"""MQTT tests — topic string generation, publisher serialization."""
from __future__ import annotations

import json

from drivers.base import RelayState, SensorReading
from mqtt import topics
from mqtt.publisher import Publisher


def test_topic_prefix_is_cultivai():
    assert topics.TOPIC_PREFIX == "cultivai"


def test_telemetry_topic_format():
    t = topics.telemetry_topic("fac-01", "veg-1")
    assert t == "cultivai/fac-01/veg-1/telemetry/climate"


def test_relay_status_topic_format():
    t = topics.relay_status_topic("fac-01", "veg-1", "hvac-1")
    assert t == "cultivai/fac-01/veg-1/relay/hvac-1/status"


def test_alarm_topic_format():
    assert topics.alarm_topic("f1", "r1") == "cultivai/f1/r1/alarm"


def test_heartbeat_topic_format():
    assert topics.heartbeat_topic("f1", "r1") == "cultivai/f1/r1/heartbeat"


def test_command_topic_format():
    assert topics.command_topic("f1", "r1", "hvac-1") == "cultivai/f1/r1/command/hvac-1"


def test_wildcards():
    assert topics.desired_state_wildcard("fac-1") == "cultivai/fac-1/+/desired_state/climate"
    assert topics.command_wildcard("fac-1") == "cultivai/fac-1/+/command/+"


class _FakeClient:
    def __init__(self):
        self.published: list[tuple[str, str, int]] = []
        self.qos = {"telemetry": 0, "alarms": 1, "heartbeat": 0}

    def qos_for(self, kind):
        return self.qos.get(kind, 0)

    def publish(self, topic, payload, qos=0, retain=False):
        self.published.append((topic, payload, qos))


def test_publisher_telemetry_serializes_sensor_reading():
    client = _FakeClient()
    pub = Publisher(client, "fac-1")
    r = SensorReading(temp_f=78.0, rh_pct=60.0, vpd_kpa=1.1, co2_ppm=1200)
    pub.publish_telemetry("veg-1", r)

    assert len(client.published) == 1
    topic, payload, qos = client.published[0]
    assert topic == "cultivai/fac-1/veg-1/telemetry/climate"
    body = json.loads(payload)
    assert body["temp_f"] == 78.0
    assert body["co2_ppm"] == 1200


def test_publisher_alarm_includes_required_fields():
    client = _FakeClient()
    pub = Publisher(client, "fac-1")
    pub.publish_alarm("veg-1", "TEMP_HIGH", "warning", "too hot")

    topic, payload, qos = client.published[0]
    assert topic == "cultivai/fac-1/veg-1/alarm"
    assert qos == 1
    body = json.loads(payload)
    assert body["code"] == "TEMP_HIGH"
    assert body["severity"] == "warning"
    assert "timestamp" in body


def test_publisher_relay_status_uses_relay_id_in_topic():
    client = _FakeClient()
    pub = Publisher(client, "fac-1")
    relay = RelayState(relay_id="dehu-1", name="dehu-1", state="on", device_type="dehumidifier")
    pub.publish_relay_status("veg-1", relay)

    topic, _, _ = client.published[0]
    assert topic == "cultivai/fac-1/veg-1/relay/dehu-1/status"


def test_publisher_heartbeat_rejects_bad_status():
    client = _FakeClient()
    pub = Publisher(client, "fac-1")
    import pytest
    with pytest.raises(ValueError):
        pub.publish_heartbeat("veg-1", "maybe")
