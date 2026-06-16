"""
flowmeter_listener.py  —  Get realtime FLOW METER data on your PC (raw MQTT).

SETUP (once):   pip install paho-mqtt
RUN:            python flowmeter_listener.py        (Ctrl+C to stop)
"""

import json
import paho.mqtt.client as mqtt

BROKER = "192.168.0.170"
PORT   = 1883
TOPIC  = "watermeter/data"


def on_connect(client, userdata, flags, rc):
    print(f"Connected to {BROKER}:{PORT}  (code {rc})")
    client.subscribe(TOPIC)
    print("Listening for realtime flow data...  (Ctrl+C to stop)\n")


def on_message(client, userdata, msg):
    d = json.loads(msg.payload.decode())
    temp = d.get("temp")
    temp_str = "err" if (temp is None or temp <= -127 or temp >= 127) else f"{temp} C"
    print(f"[FLOW]  flow={d.get('flow')} L/min  "
          f"total={d.get('total')} L  pulses={d.get('pulses')}  "
          f"temp={temp_str}  ntc={d.get('ntc_ohm')} ohm  adc={d.get('adc_raw')}")


client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, keepalive=60)
client.loop_forever()
