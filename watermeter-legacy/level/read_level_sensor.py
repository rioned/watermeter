#!/usr/bin/env python3
"""
read_level_sensor.py — Read ALL data from the Tuya ME201W liquid-level sensor
over the LOCAL network (LAN). No Tuya mobile app and no cloud are required;
it talks to the device directly using its local_key.

Device : ME201W Level Sensor   (Tuya category: ywcgq = liquid-level sensor)
ID     : bf3984311565ad553bsupl
IP     : 192.168.0.150

Usage:
    python read_level_sensor.py            # read once
    python read_level_sensor.py --loop 10  # keep reading every 10 seconds

Requires:  pip install tinytuya
"""

import sys
import json
import time

try:
    import tinytuya
except ImportError:
    sys.exit("tinytuya is not installed. Run:  pip install tinytuya")

# ─── Device credentials (from your Tuya cloud device info) ──────────────────
DEVICE_ID = "bf3984311565ad553bsupl"
DEVICE_IP = "192.168.0.150"
LOCAL_KEY = "e6yITSo4ee{[3Q`]"

# Tuya LAN protocol versions to try, newest first. A device speaks exactly one.
VERSIONS = [3.5, 3.4, 3.3, 3.2, 3.1]

# Best-effort friendly names for common liquid-level-sensor (ywcgq) data points.
# The raw DP number + value is always the source of truth; labels are a hint.
DP_LABELS = {
    "1": "liquid_state (e.g. 'normal' / 'lower' / 'upper' / 'err_echo_low' = ultrasonic echo too weak / no liquid in range)",
    "2": "liquid_depth (distance reading; -1 = no valid measurement)",
    "5": "battery_percentage (%)",
    "22": "liquid_level_percent (%)",
    "24": "fault / alarm flag (False = no fault)",
    "4": "battery_percentage (%)",
    "7": "battery_state",
    "11": "installation_height",
    "12": "max / spillover setting",
    "14": "battery_state",
    "19": "temperature",
    "101": "custom dp 101",
    "102": "custom dp 102",
}


def connect(version):
    """Build a tinytuya Device pinned to a protocol version."""
    d = tinytuya.Device(DEVICE_ID, DEVICE_IP, LOCAL_KEY)
    d.set_version(version)
    d.set_socketTimeout(5)
    d.set_socketPersistent(True)
    return d


def read_once():
    """Try each protocol version until the sensor returns its data points.

    Returns (data_dict, version) on success, or (None, last_error) on failure.
    """
    last = None
    for v in VERSIONS:
        try:
            d = connect(v)
            data = d.status()
        except Exception as e:  # noqa: BLE001 - report any connection error
            last = f"v{v}: {e}"
            continue
        if isinstance(data, dict) and "dps" in data and data["dps"]:
            return data, v
        last = f"v{v}: {data}"
    return None, last


def show(data, version):
    """Pretty-print all data points returned by the sensor."""
    dps = data["dps"]
    print(f"\n[OK] Connected with LAN protocol v{version}. "
          f"Device reported {len(dps)} data point(s):\n")
    # sort so short numeric codes come first, then longer/custom ones
    for code in sorted(dps, key=lambda x: (len(str(x)), str(x))):
        label = DP_LABELS.get(str(code), "")
        label = f"   <- {label}" if label else ""
        print(f"   DP {str(code):>4} = {dps[code]}{label}")
    interpret(dps)
    print("\nRaw JSON:")
    print(json.dumps(data, indent=2))


def interpret(dps):
    """Translate the sensor's liquid_state into a plain-language diagnosis.

    NOTE: an 'err_...' value here is the SENSOR'S measurement state, not a
    Python/script error. The script read the device fine; the ultrasonic
    sensor just couldn't get a usable echo off the liquid surface.
    """
    state = str(dps.get("1", ""))
    depth = dps.get("2", None)
    print("\nDiagnosis:")
    if state.startswith("err") or state in ("fault", "error"):
        if "low" in state:
            print(f"  Sensor state = '{state}' -> the ultrasonic ECHO came back TOO WEAK.")
            print("  The script is fine; the sensor can't 'see' the water surface. Usually:")
            print("   - Sensor not perpendicular: it must point STRAIGHT DOWN at a calm")
            print("     surface. On a domed/curved PVC tank top even a few degrees of tilt")
            print("     bounces the echo away.")
            print("   - Water is beyond the sensor's max range, or the tank is empty/very low.")
            print("   - Surface is rippled/foamy/being filled -> it scatters the sound.")
            print("   - Mounted over the inlet or too near a wall -> side echoes.")
        elif "high" in state:
            print(f"  Sensor state = '{state}' -> echo too STRONG / surface too CLOSE.")
            print("  The water is inside the sensor's near 'blind zone' (~25-40 cm).")
            print("  Raise the sensor or let the level drop below the dead band.")
        else:
            print(f"  Sensor state = '{state}' -> sensor reported a measurement fault.")
        print("  (This is the device's reading, returned correctly by the script.)")
    elif depth in (0, -1, None):
        print(f"  liquid_state='{state}' but depth={depth}: no valid distance yet.")
    else:
        print(f"  OK: liquid_state='{state}', depth={depth}. Valid measurement.")


def fail(last_error):
    print("\n[FAIL] Could not read the sensor over the LAN.")
    print("Most likely causes:")
    print("  * It is a battery sensor that SLEEPS — it only answers for a few")
    print("    seconds after a reading / level change. Trigger it, then retry.")
    print("  * The local_key changed (it rotates if you re-pair in the app).")
    print("  * The device IP is not 192.168.0.150 anymore (check your router).")
    print(f"\nLast response/error: {last_error}")


def main():
    loop_secs = 0
    if "--loop" in sys.argv:
        try:
            loop_secs = int(sys.argv[sys.argv.index("--loop") + 1])
        except (IndexError, ValueError):
            loop_secs = 10

    print(f"Reading Tuya ME201W level sensor at {DEVICE_IP} "
          f"(device {DEVICE_ID})")

    while True:
        data, info = read_once()
        if data:
            show(data, info)
        else:
            fail(info)
        if loop_secs <= 0:
            break
        print(f"\n--- next read in {loop_secs}s (Ctrl+C to stop) ---")
        try:
            time.sleep(loop_secs)
        except KeyboardInterrupt:
            print("\nStopped.")
            break

    sys.exit(0 if data else 1)


if __name__ == "__main__":
    main()
