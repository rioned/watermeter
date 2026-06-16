"""
level_simulator.py  —  Fake Tuya ME201W level sensor that PUBLISHES to the broker.

Publishes realistic level JSON to topic 'watermeter/level' (retained), in the
exact same shape the real bridge posts. NO LIBRARIES TO INSTALL (stdlib MQTT/TCP).
    python level_simulator.py        (Ctrl+C to stop)
"""

import socket, os, json, time, random, struct

HOST  = "192.168.0.170"
PORT  = 1883
TOPIC = "watermeter/level"
PERIOD = 3.0
TANK_HEIGHT_CM = 200.0

def mqtt_len(n):
    out = bytearray()
    while True:
        b = n & 0x7F; n >>= 7; out.append(b | (0x80 if n else 0))
        if not n: break
    return bytes(out)
def mqtt_str(s):
    b = s.encode(); return struct.pack(">H", len(b)) + b

sock = socket.create_connection((HOST, PORT))
cid = mqtt_str("me201w-sim-" + os.urandom(3).hex())
varhdr = mqtt_str("MQTT") + bytes([0x04, 0x02]) + struct.pack(">H", 0)
sock.sendall(bytes([0x10]) + mqtt_len(len(varhdr + cid)) + varhdr + cid)
sock.recv(4)   # CONNACK
print(f"Connected to {HOST}:{PORT}. Publishing fake level data to '{TOPIC}'... (Ctrl+C to stop)\n")

def publish_retained(topic, text):
    body = mqtt_str(topic) + text.encode()
    sock.sendall(bytes([0x31]) + mqtt_len(len(body)) + body)   # PUBLISH QoS 0, RETAIN

level, battery, draining = 65.0, 49.0, True
try:
    while True:
        if level <= 8:  draining = False
        if level >= 96: draining = True
        level += (-1.0 if draining else 1.5) + random.uniform(-0.4, 0.4)
        level = max(0.0, min(100.0, level))

        depth = round(level / 100.0 * TANK_HEIGHT_CM, 1)
        battery = max(0.0, battery - 0.002)
        state = "upper_alarm" if level >= 95 else "lower_alarm" if level <= 5 else "normal"

        lvl = round(level, 1)
        payload = {"level": lvl, "depth": depth, "battery": round(battery, 1),
                   "temp": None, "state": state, "fault": False,
                   "raw": {"1": state, "2": depth, "5": round(battery, 1), "22": lvl, "24": False},
                   "online": True, "ts": int(time.time())}
        publish_retained(TOPIC, json.dumps(payload))
        print(json.dumps(payload))
        time.sleep(PERIOD)
except KeyboardInterrupt:
    print("\nStopped."); sock.close()
