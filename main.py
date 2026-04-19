"""CultivAI BMS — Building Management System.

Polls sensors (via the configured driver), publishes telemetry/relay/alarm
state to MQTT, and runs local drift + threshold monitors. Supports two
deployment modes behind a single driver abstraction:

  * Bridge mode  — TrolMaster stays in charge. Pi is read-only.
  * Native mode  — CultivAI Pi owns PID loops and relay outputs.

Usage:
    python main.py                          # Use config/facility.yaml
    python main.py --config path/to.yaml    # Custom config
    python main.py --emulator               # Force emulator_trolmaster
    python main.py --room veg-1             # Only poll one room (debug)
    python main.py --dry-run                # Print to stdout, skip MQTT publish
    python main.py --log-level DEBUG
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Optional

import yaml

from drivers.loader import load_driver
from monitors.alerts import AlertEngine
from monitors.drift import DriftMonitor
from monitors.thresholds import ThresholdChecker, load_thresholds
from mqtt import topics as topics_mod
from mqtt.client import MQTTClient
from mqtt.publisher import Publisher

log = logging.getLogger("cultivai-bms")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="CultivAI BMS main loop")
    p.add_argument("--config", default=os.environ.get("FACILITY_CONFIG", "config/facility.yaml"))
    p.add_argument("--mqtt-config", default="config/mqtt.yaml")
    p.add_argument("--thresholds", default="config/thresholds.yaml")
    p.add_argument("--emulator", action="store_true", help="force driver=emulator_trolmaster")
    p.add_argument("--room", help="poll a single room_id only (debug)")
    p.add_argument("--dry-run", action="store_true", help="print payloads, skip MQTT publish")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p.parse_args()


def _load_yaml(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"config file not found: {p}")
    with p.open() as f:
        return yaml.safe_load(f) or {}


class _StdoutClient:
    """Dry-run replacement for MQTTClient — prints JSON payloads to stdout."""

    def __init__(self):
        self.qos = {"telemetry": 0, "alarms": 1, "commands": 1, "heartbeat": 0}

    def connect(self): pass
    def disconnect(self): pass
    def wait_connected(self, timeout=10.0): return True
    def subscribe(self, topic, qos=1): pass
    def on_message(self, topic_filter, handler): pass
    def qos_for(self, kind): return self.qos.get(kind, 0)

    def publish(self, topic, payload, qos=0, retain=False):
        print(f"[dry-run qos={qos}] {topic} {payload.decode() if isinstance(payload, bytes) else payload}")


class BMSApp:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.facility_cfg = _load_yaml(args.config)
        if args.emulator:
            self.facility_cfg["driver"] = "emulator_trolmaster"
        self.facility_id = self.facility_cfg["facility_id"]
        self.poll_interval = float(self.facility_cfg.get("poll_interval_seconds", 10))
        self.heartbeat_interval = float(self.facility_cfg.get("heartbeat_interval_seconds", 30))

        rooms = self.facility_cfg.get("rooms", [])
        if args.room:
            rooms = [r for r in rooms if r["id"] == args.room]
            if not rooms:
                raise SystemExit(f"--room {args.room} not found in config")
        self.rooms = rooms

        mqtt_cfg = _load_yaml(args.mqtt_config)
        mqtt_cfg["client_id"] = f"cultivai-bms-{self.facility_id}"
        self.mqtt: MQTTClient | _StdoutClient = (
            _StdoutClient() if args.dry_run else MQTTClient(mqtt_cfg)
        )
        self.publisher = Publisher(self.mqtt, self.facility_id)

        self.driver = load_driver(self.facility_cfg)
        self.thresholds = ThresholdChecker(load_thresholds(args.thresholds))
        self.drift = DriftMonitor()
        self.alerts = AlertEngine()

        self._stop = asyncio.Event()

    def request_stop(self) -> None:
        self._stop.set()

    def _handle_command(self, topic: str, payload: bytes) -> None:
        try:
            data = json.loads(payload.decode())
        except Exception:
            log.warning("Invalid JSON on %s", topic)
            return
        parts = topic.split("/")
        if len(parts) < 5 or parts[-2] != "command":
            log.warning("Malformed command topic %s", topic)
            return
        room_id = parts[2]
        device_id = parts[-1]
        state = data.get("state") or ("on" if data.get("value") else "off")
        log.info("Command: %s/%s -> %s", room_id, device_id, state)
        asyncio.create_task(self.driver.send_command(room_id, device_id, state))

    def _handle_desired_state(self, topic: str, payload: bytes) -> None:
        try:
            data = json.loads(payload.decode())
        except Exception:
            log.warning("Invalid JSON on %s", topic)
            return
        parts = topic.split("/")
        room_id = parts[2]
        log.info("Desired state for %s: %s", room_id, data)
        # TODO: hand off to driver for setpoint update (Part D done via config for now)

    async def _poll_room(self, room: dict) -> None:
        room_id = room["id"]
        room_type = room.get("type", "veg")
        try:
            reading = await self.driver.read_sensors(room_id)
            relays = await self.driver.read_relays(room_id)
        except Exception:
            log.exception("Poll failed for %s", room_id)
            self.publisher.publish_heartbeat(room_id, "fault")
            return

        self.publisher.publish_telemetry(room_id, reading)
        for relay in relays:
            self.publisher.publish_relay_status(room_id, relay)

        raw = []
        raw.extend(self.thresholds.check(reading, room_type))
        raw.extend(self.drift.check(room_id, reading))

        for alarm in self.alerts.ingest(room_id, raw):
            publish_room = "_facility" if alarm.facility_level else alarm.room_id
            self.publisher.publish_alarm(
                publish_room, alarm.code, alarm.severity, alarm.message
            )

    async def _poll_loop(self) -> None:
        while not self._stop.is_set():
            await asyncio.gather(
                *(self._poll_room(room) for room in self.rooms),
                return_exceptions=True,
            )
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.poll_interval)
            except asyncio.TimeoutError:
                pass

    async def _heartbeat_loop(self) -> None:
        while not self._stop.is_set():
            for room in self.rooms:
                self.publisher.publish_heartbeat(room["id"], "ok")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.heartbeat_interval)
            except asyncio.TimeoutError:
                pass

    async def run(self) -> None:
        log.info(
            "CultivAI BMS starting — facility=%s driver=%s rooms=%d dry_run=%s",
            self.facility_id,
            self.facility_cfg.get("driver"),
            len(self.rooms),
            self.args.dry_run,
        )

        self.mqtt.connect()
        self.mqtt.wait_connected(timeout=10.0)
        if isinstance(self.mqtt, MQTTClient):
            self.mqtt.subscribe(topics_mod.desired_state_wildcard(self.facility_id), qos=1)
            self.mqtt.subscribe(topics_mod.command_wildcard(self.facility_id), qos=1)
            self.mqtt.on_message(
                topics_mod.desired_state_wildcard(self.facility_id), self._handle_desired_state
            )
            self.mqtt.on_message(
                topics_mod.command_wildcard(self.facility_id), self._handle_command
            )

        await self.driver.initialize()

        try:
            await asyncio.gather(self._poll_loop(), self._heartbeat_loop())
        finally:
            log.info("Shutting down")
            await self.driver.shutdown()
            self.mqtt.disconnect()


def _install_signal_handlers(loop: asyncio.AbstractEventLoop, app: BMSApp) -> None:
    def handler():
        log.info("Signal received — stopping")
        app.request_stop()

    # SIGINT works everywhere; SIGTERM is POSIX only.
    if sys.platform == "win32":
        return
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handler)
        except NotImplementedError:
            pass


def main() -> int:
    args = parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = BMSApp(args)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    _install_signal_handlers(loop, app)
    try:
        loop.run_until_complete(app.run())
    except KeyboardInterrupt:
        app.request_stop()
        loop.run_until_complete(asyncio.sleep(0))
    finally:
        loop.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
