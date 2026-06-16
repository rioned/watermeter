"""
watermeter_listener.py  —  Get realtime water LEVEL data on your PC (raw MQTT).

SETUP (once):   pip install paho-mqtt
RUN:            python watermeter_listener.py        (Ctrl+C to stop)
"""

import json
import paho.mqtt.client as mqtt

BROKER = "192.168.0.170"
PORT   = 1883
TOPICS = ["watermeter/level", "watermeter/data"]


def on_connect(client, userdata, flags, rc):
    print(f"Connected to {BROKER}:{PORT}  (code {rc})")
    for t in TOPICS:
        client.subscribe(t)
    print("Listening for realtime data...  (Ctrl+C to stop)\n")


def on_message(client, userdata, msg):
    data = json.loads(msg.payload.decode())
    if msg.topic == "watermeter/level":
        if data.get("online"):
            print(f"[TANK]  level={data.get('level')}%  "
                  f"depth={data.get('depth')} cm  "
                  f"battery={data.get('battery')}%  "
                  f"state={data.get('state')}")
        else:
            print("[TANK]  sensor offline / asleep")
    elif msg.topic == "watermeter/data":
        print(f"[FLOW]  flow={data.get('flow')} L/min  "
              f"total={data.get('total')} L  "
              f"temp={data.get('temp')} C")


client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, keepalive=60)
client.loop_forever()
