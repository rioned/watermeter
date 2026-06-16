"""
flow_simulator.py  —  Fake ESP8266 flow meter that PUBLISHES to the broker.

Publishes realistic flow/temp JSON to topic 'watermeter/data' every second,
exactly like the firmware. NO LIBRARIES TO INSTALL (stdlib raw MQTT/TCP).
    python flow_simulator.py        (Ctrl+C to stop)
"""

import socket, os, json, time, math, random, struct

HOST  = "192.168.0.170"
PORT  = 1883
TOPIC = "watermeter/data"
PERIOD = 1.0

PULSES_PER_LITER = 450.0
R25, BETA, SERIES_R, ADC_MAX = 10000.0, 3950.0, 10000.0, 1023.0

def mqtt_len(n):
    out = bytearray()
    while True:
        b = n & 0x7F; n >>= 7; out.append(b | (0x80 if n else 0))
        if not n: break
    return bytes(out)
def mqtt_str(s):
    b = s.encode(); return struct.pack(">H", len(b)) + b

sock = socket.create_connection((HOST, PORT))
cid = mqtt_str("esp8266-sim-" + os.urandom(3).hex())
varhdr = mqtt_str("MQTT") + bytes([0x04, 0x02]) + struct.pack(">H", 0)
sock.sendall(bytes([0x10]) + mqtt_len(len(varhdr + cid)) + varhdr + cid)
sock.recv(4)   # CONNACK
print(f"Connected to {HOST}:{PORT}. Publishing fake flow data to '{TOPIC}'... (Ctrl+C to stop)\n")

def publish(topic, text):
    body = mqtt_str(topic) + text.encode()
    sock.sendall(bytes([0x30]) + mqtt_len(len(body)) + body)

total, flow, tap_open, t = 0.0, 0.0, False, 0
try:
    while True:
        t += 1
        if random.random() < 0.08: tap_open = not tap_open
        target = random.uniform(2.0, 12.0) if tap_open else 0.0
        flow += (target - flow) * 0.4 + random.uniform(-0.2, 0.2)
        flow = max(0.0, flow)

        litres = flow / 60.0 * PERIOD
        pulses = int(round(litres * PULSES_PER_LITER))
        total += litres

        temp = 24.0 + 1.5 * math.sin(t / 30.0) + random.uniform(-0.1, 0.1)
        ntc  = R25 * math.exp(BETA * (1.0 / (temp + 273.15) - 1.0 / 298.15))
        adc_raw = int(round(ADC_MAX * ntc / (SERIES_R + ntc)))

        payload = {"pulses": pulses, "flow": round(flow, 2), "total": round(total, 3),
                   "temp": round(temp, 1), "ntc_ohm": round(ntc, 1), "adc_raw": adc_raw}
        publish(TOPIC, json.dumps(payload))
        print(json.dumps(payload))
        time.sleep(PERIOD)
except KeyboardInterrupt:
    print("\nStopped."); sock.close()
