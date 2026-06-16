"""
watermeter_ws.py  —  Realtime water LEVEL data over MQTT-over-WebSocket.

NO LIBRARIES TO INSTALL (stdlib only).  RUN:  python watermeter_ws.py
"""

import socket, os, base64, json, struct

HOST = "192.168.0.170"
PORT = 9003
PATH = "/mqtt"
TOPICS = ["watermeter/level", "watermeter/data"]

sock = socket.create_connection((HOST, PORT))
key = base64.b64encode(os.urandom(16)).decode()
sock.sendall((
    f"GET {PATH} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\n"
    "Upgrade: websocket\r\nConnection: Upgrade\r\n"
    f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
    "Sec-WebSocket-Protocol: mqtt\r\n\r\n").encode())
resp = b""
while b"\r\n\r\n" not in resp:
    resp += sock.recv(1)
if b"101" not in resp.split(b"\r\n")[0]:
    raise SystemExit("WebSocket handshake failed:\n" + resp.decode(errors="replace"))
print(f"WebSocket connected to ws://{HOST}:{PORT}{PATH}")


def ws_send(data):
    header = bytearray([0x82]); n = len(data)
    if n < 126: header.append(0x80 | n)
    elif n < 65536: header.append(0x80 | 126); header += struct.pack(">H", n)
    else: header.append(0x80 | 127); header += struct.pack(">Q", n)
    mask = os.urandom(4); header += mask
    sock.sendall(bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

_buf = b""
def _recv(n):
    global _buf
    while len(_buf) < n:
        chunk = sock.recv(4096)
        if not chunk: raise ConnectionError("socket closed")
        _buf += chunk
    out, _buf = _buf[:n], _buf[n:]; return out

def ws_recv():
    b0, b1 = _recv(2); length = b1 & 0x7F
    if length == 126: length = struct.unpack(">H", _recv(2))[0]
    elif length == 127: length = struct.unpack(">Q", _recv(8))[0]
    return _recv(length)


def mqtt_len(n):
    out = bytearray()
    while True:
        b = n & 0x7F; n >>= 7; out.append(b | (0x80 if n else 0))
        if not n: break
    return bytes(out)
def mqtt_str(s):
    b = s.encode(); return struct.pack(">H", len(b)) + b

payload = mqtt_str("py-ws-" + os.urandom(3).hex())
varhdr  = mqtt_str("MQTT") + bytes([0x04, 0x02]) + struct.pack(">H", 0)
ws_send(bytes([0x10]) + mqtt_len(len(varhdr + payload)) + varhdr + payload)
ws_recv()  # CONNACK
print("MQTT connected (no password). Subscribing...")
sub = struct.pack(">H", 1)
for t in TOPICS: sub += mqtt_str(t) + bytes([0x00])
ws_send(bytes([0x82]) + mqtt_len(len(sub)) + sub)
ws_recv()  # SUBACK
print("Listening for realtime data...  (Ctrl+C to stop)\n")

mqtt_buf = b""
while True:
    mqtt_buf += ws_recv()
    while len(mqtt_buf) >= 2:
        mult, rl, i = 1, 0, 1
        while True:
            if i >= len(mqtt_buf): rl = None; break
            byte = mqtt_buf[i]; rl += (byte & 0x7F) * mult; mult *= 128; i += 1
            if not (byte & 0x80): break
        if rl is None or len(mqtt_buf) < i + rl: break
        ptype = mqtt_buf[0] & 0xF0; body = mqtt_buf[i:i + rl]; mqtt_buf = mqtt_buf[i + rl:]
        if ptype == 0x30:
            tlen = struct.unpack(">H", body[:2])[0]
            topic = body[2:2 + tlen].decode()
            data = json.loads(body[2 + tlen:].decode())
            if topic == "watermeter/level":
                if data.get("online"):
                    print(f"[TANK]  level={data.get('level')}%  "
                          f"depth={data.get('depth')} cm  "
                          f"battery={data.get('battery')}%  state={data.get('state')}")
                else:
                    print("[TANK]  sensor offline / asleep")
            elif topic == "watermeter/data":
                print(f"[FLOW]  flow={data.get('flow')} L/min  "
                      f"total={data.get('total')} L  temp={data.get('temp')} C")
            else:
                print(topic, data)
