# CultivAI BMS

The Building Management System for CultivAI — a pure-Python service that runs on a Raspberry Pi (or a WSL2 emulator), reads sensors + relay state, and publishes telemetry to MQTT. One of three CultivAI apps; the companion Desktop (React) and Employee Mobile (React PWA) apps consume telemetry downstream via the shared FastAPI backend.

## Two deployment modes

| Mode       | Who controls the room           | What the Pi does                                            |
|------------|---------------------------------|-------------------------------------------------------------|
| **Bridge** | Client's existing TrolMaster    | Read-only — translates TrolMaster API/Modbus → MQTT         |
| **Native** | CultivAI Pi hardware            | Full control — sensors + PID loops + relays + MQTT          |

Both modes publish **identical** MQTT messages. The backend and Desktop BMS Monitor don't know (or care) which mode is active — that's the whole point of the driver abstraction in `drivers/base.py`.

## Quick start — emulator (no hardware needed)

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Dry-run: print telemetry to stdout, no MQTT broker required.
python main.py --emulator --dry-run --log-level DEBUG
```

With an MQTT broker running locally (`mosquitto -v`), drop `--dry-run`:

```bash
python main.py --emulator
# In another terminal:
mosquitto_sub -h localhost -t "cultivai/#" -v
```

## Configuration

Three YAML files in `config/`:

| File               | What it controls                                      |
|--------------------|-------------------------------------------------------|
| `facility.yaml`    | Facility ID, driver, room list with targets + TrolMaster IPs |
| `thresholds.yaml`  | Alarm bounds per room type (veg / flower / dry / cure / clone) |
| `mqtt.yaml`        | Broker host, port, credentials, QoS policy            |

Secrets (MQTT password, API keys) go in `.env` — see `.env.example`.

## MQTT topics

All topics prefix with `cultivai/{facility_id}/{room_id}/`.

| Topic                                            | Direction      | QoS | Payload                                      |
|--------------------------------------------------|----------------|-----|----------------------------------------------|
| `telemetry/climate`                              | Pi → broker    | 0   | `SensorReading` JSON (temp/RH/VPD/CO2/…)     |
| `relay/{relay_id}/status`                        | Pi → broker    | 0   | `RelayState` JSON                            |
| `alarm`                                          | Pi → broker    | 1   | `{code, severity, message, timestamp}`       |
| `heartbeat`                                      | Pi → broker    | 0   | `{status, timestamp}`                        |
| `desired_state/climate`                          | broker → Pi    | 1   | `{temp_f, rh_pct, co2_ppm}`                  |
| `command/{device_id}`                            | broker → Pi    | 1   | `{state: "on"\|"off"}` or `{value: 0\|1}`    |

Facility-level alerts use `_facility` as the room segment.

## CLI flags

```
python main.py [--config PATH] [--mqtt-config PATH] [--thresholds PATH]
               [--emulator] [--room ROOM_ID] [--dry-run]
               [--log-level DEBUG|INFO|WARNING|ERROR]
```

## Raspberry Pi install

```bash
curl -sSL https://raw.githubusercontent.com/HouseOfBrandsAI/cultivai-bms/main/install.sh | bash
sudo systemctl start cultivai-bms
journalctl -u cultivai-bms -f
```

The installer drops the repo into `/opt/cultivai-bms`, creates a venv, and registers `cultivai-bms.service` with systemd. Edit `config/facility.yaml` and `.env` before starting.

## Layout

```
drivers/          BaseDriver + TrolMaster + native (hardware-specific)
mqtt/             paho-mqtt wrapper + topic namespace + publisher
monitors/         Thresholds, drift detection, alert dedup/escalation
config/           facility.yaml, thresholds.yaml, mqtt.yaml
emulator/         Virtual TrolMaster + native + scenarios for dev
tests/            pytest — driver, mqtt, monitors, emulator
main.py           Async main loop (poll + heartbeat concurrently)
install.sh        Pi bootstrap
cultivai-bms.service  systemd unit
```

## Tests

```bash
pip install pytest pytest-asyncio
python -m pytest tests/ -v
```

## Design principles (from the architecture docs)

1. **Driver abstraction is the whole game.** Main loop imports `BaseDriver`, never a concrete driver. Swapping TrolMaster for native hardware is a config change.
2. **Edge is the final safety layer.** `drivers/native/safety.py` enforces hard bounds (temp > 95 → HVAC force-on, CO2 > 2000 → injection off) before any AI/backend command reaches a relay.
3. **MQTT is transport, not logic.** No rules, no AI, no recipe evaluation in the broker path. Decisions happen in the Pi (deterministic) or the FastAPI backend (supervisory).
4. **Bridge mode commands are no-ops.** When TrolMaster is in charge, `send_command()` logs a warning and returns False — CultivAI observes, doesn't override.
