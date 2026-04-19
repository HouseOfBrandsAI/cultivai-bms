"""paho-mqtt wrapper with auto-reconnect, QoS policy, and handler dispatch.

Thread-safety: paho runs its own network loop thread (loop_start). All
publish() calls are thread-safe. The handler dispatch runs on the paho
thread — handlers should be fast; hand off to a queue if you need to do
blocking work.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)

MessageHandler = Callable[[str, bytes], None]

DEFAULT_QOS = {
    "telemetry": 0,
    "alarms": 1,
    "commands": 1,
    "heartbeat": 0,
}


class MQTTClient:
    def __init__(self, config: dict):
        broker = config.get("broker", {})
        self.host = broker.get("host", "localhost")
        self.port = int(broker.get("port", 1883))
        self.username = broker.get("username") or None
        self.password = broker.get("password") or None
        self.keepalive = int(broker.get("keepalive", 60))
        self.client_id = config.get("client_id", "cultivai-bms")

        qos_cfg = config.get("qos", {})
        self.qos = {**DEFAULT_QOS, **qos_cfg}

        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=self.client_id
        )
        if self.username:
            self._client.username_pw_set(self.username, self.password or "")

        # Exponential backoff between reconnect attempts: 1s → 30s.
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        self._handlers: list[tuple[str, MessageHandler]] = []
        self._subscriptions: list[tuple[str, int]] = []
        self._connected = threading.Event()

    def connect(self) -> None:
        log.info("Connecting MQTT to %s:%s as %s", self.host, self.port, self.client_id)
        self._client.connect_async(self.host, self.port, self.keepalive)
        self._client.loop_start()

    def disconnect(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()
        self._connected.clear()

    def wait_connected(self, timeout: float = 10.0) -> bool:
        return self._connected.wait(timeout)

    def subscribe(self, topic: str, qos: int = 1) -> None:
        self._subscriptions.append((topic, qos))
        if self._connected.is_set():
            self._client.subscribe(topic, qos)

    def on_message(self, topic_filter: str, handler: MessageHandler) -> None:
        self._handlers.append((topic_filter, handler))

    def publish(self, topic: str, payload: str | bytes, qos: int = 0, retain: bool = False) -> None:
        info = self._client.publish(topic, payload, qos=qos, retain=retain)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            log.warning("Publish rc=%s for %s", info.rc, topic)

    def qos_for(self, kind: str) -> int:
        return int(self.qos.get(kind, 0))

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0 or getattr(reason_code, "is_failure", True) is False:
            log.info("MQTT connected")
            self._connected.set()
            for topic, qos in self._subscriptions:
                client.subscribe(topic, qos)
        else:
            log.error("MQTT connect failed: %s", reason_code)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        log.warning("MQTT disconnected: %s", reason_code)
        self._connected.clear()

    def _on_message(self, client, userdata, msg):
        for topic_filter, handler in self._handlers:
            if mqtt.topic_matches_sub(topic_filter, msg.topic):
                try:
                    handler(msg.topic, msg.payload)
                except Exception:
                    log.exception("Handler failed for %s", msg.topic)
