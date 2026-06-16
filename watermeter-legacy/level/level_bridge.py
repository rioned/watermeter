#!/usr/bin/env python3
"""
level_bridge.py — Tuya ME201W liquid-level sensor -> MQTT bridge (LEGACY plaintext stack)

Reads the ME201W ultrasonic level sensor over the LAN (via read_level_sensor.py /
tinytuya) and republishes a clean, normalized JSON document to the watermeter MQTT
broker so the dashboard can show tank level alongside flow + temperature.

Topic   : watermeter/level   (retained, so the dashboard gets the last value on load)
Payload :
    {
      "online":  true|false,        # could we read the sensor this cycle?
      "level":   <percent>|null,    # DP 22  liquid_level_percent
      "depth":   <cm>|null,         # DP 2   liquid_depth (-1 => null)
      "battery": <percent>|null,    # DP 5 / DP 4
      "temp":    <degC>|null,       # DP 19
      "state":   "normal"|"lower"|"err_echo_low"|...,   # DP 1 liquid_state
      "fault":   true|false,        # DP 24
      "ts":      <unix seconds>,
      "raw":     {<all dps>},       # source of truth
      "error":   "<reason>"         # only present when online == false
    }

This belongs to the LEGACY (plaintext) stack: it talks to the broker on 1883 with
no auth/TLS. For local/LAN use only.

Usage:
    python3 level_bridge.py                       # loop forever, real sensor
    python3 level_bridge.py --once                # publish a single reading
    python3 level_bridge.py --simulate            # fake-but-realistic data (no sensor)
    python3 level_bridge.py --interval 30         # seconds between reads (default 15)
    python3 level_bridge.py --broker 192.168.0.170 --port 1883 --topic watermeter/level
"""

import argparse
import json
import math
import os
import random
import sys
import time

import paho.mqtt.client as mqtt

# Reuse the device credentials + LAN read logic from the original tool.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import read_level_sensor as rls  # provides read_once()
    _HAVE_RLS = True
except Exception as _e:  # noqa: BLE001
    rls = None
    _HAVE_RLS = False
    _RLS_ERR = str(_e)


def _num(v):
    """Coerce a DP value to float if it looks numeric, else return as-is/None."""
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def normalize(dps):
    """Map raw Tuya data points to the dashboard's clean schema."""
    depth = _num(dps.get("2"))
    battery = dps.get("5", dps.get("4"))
    state = str(dps.get("1", "")) if dps.get("1") is not None else None
    fault = dps.get("24")
    return {
        "level": _num(dps.get("22")),
        "depth": depth,
        "battery": _num(battery),
        "temp": _num(dps.get("19")),
        "state": state,
        "fault": bool(fault) if fault is not None else None,
        "raw": dps,
    }


def read_real():
    """Return a normalized payload dict from the live sensor (online True/False)."""
    if not _HAVE_RLS:
        return {"online": False, "ts": int(time.time()),
                "error": f"read_level_sensor import failed: {_RLS_ERR}"}
    data, info = rls.read_once()
    if data and data.get("dps"):
        payload = normalize(data["dps"])
        payload["online"] = True
        payload["ts"] = int(time.time())
        return payload
    return {"online": False, "ts": int(time.time()),
            "error": f"sensor unreachable/asleep: {info}"}


# --- simulation -------------------------------------------------------------
_sim_t = 0.0


def read_sim():
    """Realistic fake data for testing the pipeline without the physical sensor."""
    global _sim_t
    _sim_t += 1
    level = 68 + 6 * math.sin(_sim_t / 8.0) + random.uniform(-0.5, 0.5)
    level = max(0.0, min(100.0, level))
    depth = round(40 + level * 1.2, 1)            # cm, roughly tracks level
    return {
        "online": True,
        "level": round(level, 1),
        "depth": depth,
        "battery": round(92 - _sim_t * 0.01, 1),
        "temp": round(24 + math.sin(_sim_t / 20.0), 1),
        "state": "normal",
        "fault": False,
        "ts": int(time.time()),
        "raw": {"1": "normal", "2": depth, "22": round(level, 1)},
    }


def main():
    ap = argparse.ArgumentParser(description="Tuya ME201W level sensor -> MQTT bridge")
    ap.add_argument("--broker", default=os.environ.get("WM_BROKER", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("WM_PORT", "1883")))
    ap.add_argument("--topic", default=os.environ.get("WM_TOPIC", "watermeter/level"))
    ap.add_argument("--interval", type=int, default=15, help="seconds between reads")
    ap.add_argument("--once", action="store_true", help="publish a single reading and exit")
    ap.add_argument("--simulate", action="store_true", help="publish fake data (no sensor)")
    ap.add_argument("--client-id", default="watermeter-level-bridge")
    args = ap.parse_args()

    reader = read_sim if args.simulate else read_real

    client = mqtt.Client(client_id=args.client_id)
    client.connect(args.broker, args.port, keepalive=60)
    client.loop_start()
    mode = "SIMULATE" if args.simulate else "LIVE sensor"
    print(f"[level_bridge] {mode} -> mqtt://{args.broker}:{args.port} topic '{args.topic}' "
          f"every {args.interval}s", flush=True)

    try:
        while True:
            payload = reader()
            client.publish(args.topic, json.dumps(payload), qos=0, retain=True)
            tag = "OK " if payload.get("online") else "OFF"
            print(f"[{tag}] {json.dumps(payload)}", flush=True)
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[level_bridge] stopped.", flush=True)
    finally:
        time.sleep(0.2)  # let the last retained publish flush
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
