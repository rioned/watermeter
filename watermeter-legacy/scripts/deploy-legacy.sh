#!/usr/bin/env bash
# deploy-legacy.sh — Deploy plaintext (original) watermeter stack
set -e
PI_IP=$(ip -4 addr show wlan0 | grep -oP '(?<=inet\s)\d+(\.\d+){3}' 2>/dev/null || echo "$(hostname -I | awk '{print $1}')")
echo "=== Deploying LEGACY (plaintext) stack on $PI_IP ==="

# 1. Broker config
echo "[1/5] Installing Mosquitto plaintext config..."
sudo cp broker/watermeter.conf /etc/mosquitto/conf.d/watermeter.conf
# Remove auth files if present
sudo rm -f /etc/mosquitto/passwd /etc/mosquitto/aclfile 2>/dev/null || true

# 2. Restart broker
echo "[2/5] Restarting Mosquitto..."
sudo systemctl restart mosquitto
sleep 1

# 3. Dashboard files
echo "[3/5] Deploying plaintext dashboard..."
cp dashboard/index.html /home/kali/watermeter-web/index.html

# 4. Restart dashboard
echo "[4/5] Restarting dashboard service..."
sudo cp dashboard/watermeter-web.service /etc/systemd/system/watermeter-web.service
sudo systemctl daemon-reload && sudo systemctl restart watermeter-web

# 5. Upload firmware
echo "[5/5] Uploading legacy firmware to NodeMCU..."
arduino-cli compile --fqbn esp8266:esp8266:nodemcuv2 firmware/ 2>&1 | tail -3
PORT=$(arduino-cli board list 2>/dev/null | grep 'ttyUSB' | awk '{print $1}')
if [ -n "$PORT" ]; then
  arduino-cli upload -p "$PORT" --fqbn esp8266:esp8266:nodemcuv2 firmware/ 2>&1 | tail -2
else
  echo "WARNING: No NodeMCU port found. Upload skipped."
fi

echo "=== LEGACY deploy complete ==="
echo "Dashboard: http://$PI_IP:8080"
echo "MQTT:      $PI_IP:1883 (plaintext)"
echo "WS:        $PI_IP:9001 (plaintext)"
echo "WARNING: No encryption — local/LAN only!"
