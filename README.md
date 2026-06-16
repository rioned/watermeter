# Water Meter — IoT Telemetry Stack

End-to-end water-tank monitoring: an **ESP8266 flow + temperature meter** and a
**Tuya ME201W ultrasonic level sensor**, published over **MQTT** to a Mosquitto
broker and shown on a live web **dashboard**. Includes Python clients and
simulators so the whole system can be exercised without the physical hardware.

> ⚠️ **Private repo / local-LAN dev stack.** The `watermeter-legacy/` firmware and
> level reader contain real device credentials (WiFi password, Tuya `local_key`).
> Keep this repository private. The legacy broker is intentionally plaintext +
> anonymous — for local network use only.

## Architecture

```
ESP8266 flow meter ─┐                         ┌─ Web dashboard (HTTP + ws)
                    ├─► Mosquitto broker ──────┤
Tuya ME201W level ──┘   watermeter/data        └─ Python clients / simulators
 (via level bridge)     watermeter/level
```

- **MQTT (plaintext):** `192.168.0.170:1883`
- **MQTT over WebSocket:** `ws://192.168.0.170:9003`  (dashboard transport)
- **Topics:** `watermeter/data` (flow + temp), `watermeter/level` (tank level)

## Layout

```
watermeter-legacy/          The deployable stack (runs on a Raspberry Pi / Kali)
  firmware/firmware.ino       ESP8266 sketch: flow (450 pulses/L) + NTC temp -> MQTT
  broker/watermeter.conf      Mosquitto plaintext config (1883 + 9001 ws)
  dashboard/                  HTML dashboard (tiles + charts + tank gauge) + libs
  level/                      Tuya ME201W -> MQTT bridge (level_bridge.py) + service
  scripts/                    deploy + start helpers
clients/                    Run on any PC to consume / simulate the data
  watermeter_listener.py      Level via raw MQTT          (needs: pip install paho-mqtt)
  watermeter_ws.py            Level via MQTT-over-WebSocket (no install, stdlib)
  flowmeter_listener.py       Flow via raw MQTT           (needs paho-mqtt)
  flowmeter_ws.py             Flow via MQTT-over-WebSocket (no install)
  flow_simulator.py           Publishes fake flow data
  level_simulator.py          Publishes fake level data
  tank_system_simulator.py    ONE synced 500 L tank: flow meter on the outlet,
                              so flow=0 while filling, >0 while draining; level
                              drops by exactly the litres metered out.
```

## Quick start

Consume live data from any PC (no install needed):

```bash
python clients/watermeter_ws.py     # tank level
python clients/flowmeter_ws.py      # flow + temperature
```

Simulate the whole system (no hardware needed):

```bash
python clients/tank_system_simulator.py        # synced flow + level for a 500 L tank
# speed up the tank cycle:  TIME_SCALE=10 python clients/tank_system_simulator.py
```

Deploy the stack on the Pi:

```bash
cd watermeter-legacy
sudo ./scripts/deploy-legacy.sh     # broker + dashboard + firmware
./scripts/deploy-level.sh           # add the Tuya level bridge
```

## Payloads

`watermeter/data` (flow meter):
```json
{"pulses":12,"flow":1.6,"total":3.245,"temp":24.3,"ntc_ohm":9800.0,"adc_raw":512}
```

`watermeter/level` (level sensor):
```json
{"level":64.1,"depth":128.2,"battery":49.0,"temp":null,"state":"normal",
 "fault":false,"online":true,"ts":1781607568,"raw":{"1":"normal","2":128.2,"5":49.0,"22":64.1,"24":false}}
```
