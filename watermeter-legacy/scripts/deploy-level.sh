#!/usr/bin/env bash
# deploy-level.sh — Deploy the Tuya ME201W level-sensor bridge into the LEGACY stack.
# Adds tank-level telemetry (topic watermeter/level) alongside flow+temp.
# Plaintext / LAN only — matches the legacy broker (1883 mqtt, 9001 ws).
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"   # watermeter-legacy/
LEVEL="$HERE/level"
echo "=== Deploying LEVEL bridge from $LEVEL ==="

# 1. Python venv + deps (tinytuya + paho-mqtt), PEP-668 safe
echo "[1/4] Setting up venv..."
[ -d "$LEVEL/venv" ] || python3 -m venv "$LEVEL/venv"
"$LEVEL/venv/bin/pip" install -q --upgrade pip
"$LEVEL/venv/bin/pip" install -q -r "$LEVEL/requirements.txt"

# 2. Dashboard (legacy plaintext, includes the new Level section)
echo "[2/4] Deploying dashboard with level UI..."
cp "$HERE/dashboard/index.html" /home/kali/watermeter-web/index.html

# 3. Install + start the level bridge service
echo "[3/4] Installing watermeter-level.service..."
sudo cp "$LEVEL/watermeter-level.service" /etc/systemd/system/watermeter-level.service
sudo systemctl daemon-reload
sudo systemctl enable --now watermeter-level

# 4. Status
echo "[4/4] Status:"
systemctl --no-pager --full status watermeter-level | head -n 6 || true
echo "=== LEVEL deploy complete ==="
echo "Bridge publishes: watermeter/level (retained) -> broker 127.0.0.1:1883"
echo "Dashboard shows Tank Level via ws://<host>:9001"
echo "Tip: test without the sensor ->  $LEVEL/venv/bin/python $LEVEL/level_bridge.py --simulate"
