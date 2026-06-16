"""
tank_system_simulator.py  —  ONE realtime simulator for the whole water system.

Combines the flow meter (watermeter/data) and the level sensor (watermeter/level)
into a single, PHYSICALLY SYNCED model of a 500-litre tank:

  * One source of truth = the tank volume (litres).
  * The FLOW METER is on the tank OUTLET, so it only sees water LEAVING.
        - Tank DRAINING  -> flow > 0, and the level drops by exactly that volume.
        - Tank FILLING   -> flow = 0  (nothing leaves the outlet while filling).
  * The LEVEL SENSOR reports level / depth / state from the same volume.

So the two sensors always agree, like a real installation.

NO LIBRARIES TO INSTALL.  Built-in modules only (raw MQTT over TCP).
    python tank_system_simulator.py

Tip: speed up the tank cycle for a demo with the TIME_SCALE env var, e.g.
    set TIME_SCALE=60          (Windows)   ->  1 real second = 60 tank seconds
"""

import socket, os, json, time, math, random, struct

# ── broker ──────────────────────────────────────────────────────────────────
HOST = "192.168.0.170"
PORT = 1883
TOPIC_FLOW  = "watermeter/data"
TOPIC_LEVEL = "watermeter/level"

# ── tank / physics ──────────────────────────────────────────────────────────
TANK_L         = 500.0          # tank capacity (litres)
TANK_HEIGHT_CM = 200.0           # water column depth at 100 % full
LOW_PCT, HIGH_PCT = 15.0, 95.0   # pump turns ON at 15 %, OFF at 95 %
FILL_RATE      = 200.0           # pump inflow when filling (L/min)
PULSES_PER_LITER = 450.0         # flow-meter constant (matches firmware)
R25, BETA, SERIES_R, ADC_MAX = 10000.0, 3950.0, 10000.0, 1023.0  # NTC temp model

PERIOD     = 1.0                                     # publish flow every 1 s (like firmware)
TIME_SCALE = float(os.environ.get("TIME_SCALE", 1)) # simulated seconds per real second
LEVEL_EVERY = 3                                      # publish level every 3rd tick


# ── minimal raw-MQTT-over-TCP helpers ───────────────────────────────────────
def mqtt_len(n):
    out = bytearray()
    while True:
        b = n & 0x7F; n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n: break
    return bytes(out)

def mqtt_str(s):
    b = s.encode(); return struct.pack(">H", len(b)) + b

sock = socket.create_connection((HOST, PORT))
cid = mqtt_str("tank-sim-" + os.urandom(3).hex())
varhdr = mqtt_str("MQTT") + bytes([0x04, 0x02]) + struct.pack(">H", 0)
sock.sendall(bytes([0x10]) + mqtt_len(len(varhdr + cid)) + varhdr + cid)
sock.recv(4)   # CONNACK
print(f"Connected to {HOST}:{PORT}.  Tank={TANK_L:.0f} L  time x{TIME_SCALE:.0f}\n"
      f"Publishing '{TOPIC_FLOW}' + '{TOPIC_LEVEL}' (synced)...  (Ctrl+C to stop)\n")

def publish(topic, text, retain=False):
    body = mqtt_str(topic) + text.encode()
    sock.sendall(bytes([0x31 if retain else 0x30]) + mqtt_len(len(body)) + body)  # PUBLISH QoS0


# ── simulation state ────────────────────────────────────────────────────────
volume   = TANK_L * 0.90      # start near full so it drains first
total    = 0.0               # flow-meter totaliser (cumulative litres OUT)
flow     = 0.0               # current outflow L/min
target   = 40.0              # outflow we are easing toward (during draining)
battery  = 49.0              # level-sensor battery %
filling  = False             # pump state
tick     = 0


def temperature_block(t):
    """Water temp + NTC + ADC, mutually consistent (flow-meter has the NTC)."""
    temp = 24.0 + 1.5 * math.sin(t / 120.0) + random.uniform(-0.1, 0.1)
    ntc  = R25 * math.exp(BETA * (1.0 / (temp + 273.15) - 1.0 / 298.15))
    adc  = int(round(ADC_MAX * ntc / (SERIES_R + ntc)))
    return round(temp, 1), round(ntc, 1), adc


try:
    while True:
        tick += 1
        dt_min = (PERIOD * TIME_SCALE) / 60.0      # minutes of tank-time this tick

        # pump hysteresis: ON below LOW%, OFF above HIGH%
        pct_now = volume / TANK_L * 100.0
        if pct_now <= LOW_PCT:  filling = True
        if pct_now >= HIGH_PCT: filling = False

        if filling:
            # FILLING: water comes IN through the inlet; the outlet flow meter sees nothing
            volume = min(TANK_L, volume + FILL_RATE * dt_min)
            flow = 0.0
            pulses = 0
        else:
            # DRAINING: water goes OUT through the meter; level drops to match
            if random.random() < 0.05:                      # occasionally change demand
                target = random.uniform(15.0, 90.0)
            flow += (target - flow) * 0.3 + random.uniform(-1.5, 1.5)
            flow = max(2.0, flow)
            litres_out = flow / 60.0 * (PERIOD * TIME_SCALE)
            if litres_out > volume:                          # can't drain more than is there
                litres_out = volume
            volume -= litres_out
            total  += litres_out
            pulses  = int(round(litres_out * PULSES_PER_LITER))

        battery = max(0.0, battery - 0.0005)
        pct  = volume / TANK_L * 100.0
        depth = round(volume / TANK_L * TANK_HEIGHT_CM, 1)
        state = "upper_alarm" if pct >= 98 else "lower_alarm" if pct <= 2 else "normal"
        temp, ntc, adc = temperature_block(tick)

        # 1) FLOW METER  -> watermeter/data  (every tick, like the firmware)
        flow_payload = {
            "pulses": pulses,
            "flow":   round(flow, 2),
            "total":  round(total, 3),
            "temp":   temp,
            "ntc_ohm": ntc,
            "adc_raw": adc,
        }
        publish(TOPIC_FLOW, json.dumps(flow_payload))

        # 2) LEVEL SENSOR -> watermeter/level (every few ticks, retained)
        if tick % LEVEL_EVERY == 1:
            lvl = round(pct, 1)
            level_payload = {
                "level": lvl, "depth": depth, "battery": round(battery, 1),
                "temp": None, "state": state, "fault": False,
                "raw": {"1": state, "2": depth, "5": round(battery, 1),
                        "22": lvl, "24": False},
                "online": True, "ts": int(time.time()),
            }
            publish(TOPIC_LEVEL, json.dumps(level_payload), retain=True)

        mode = "FILL " if filling else "DRAIN"
        print(f"[{mode}] vol={volume:6.0f}L  level={pct:5.1f}%  "
              f"flow={flow:5.1f} L/min  total={total:8.1f}L")
        time.sleep(PERIOD)
except KeyboardInterrupt:
    print("\nStopped.")
    sock.close()
