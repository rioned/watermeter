#!/usr/bin/env bash
# start_dashboard.sh — bring up the LEGACY plaintext dashboard on FREE ports,
# without touching the live secure stack (TLS 8883 / WSS 9001 / HTTPS 8443).
#   MQTT 1883  |  WebSocket 9003  |  HTTP dashboard 8080
set -u
ROOT=/home/kali/watermeter-legacy
RUN=/tmp/wm-run
mkdir -p "$RUN"

echo "=== stopping any previous legacy-run processes ==="
pkill -f "mosquitto -c $RUN/broker.conf" 2>/dev/null || true
pkill -f "http.server 8080" 2>/dev/null || true
pkill -f "level_bridge.py" 2>/dev/null || true
sleep 1

echo "=== [1/4] plaintext broker (mqtt 1883 / ws 9003) ==="
cat > "$RUN/broker.conf" <<'EOF'
allow_anonymous true
listener 1883
protocol mqtt
listener 9003
protocol websockets
EOF
mosquitto -c "$RUN/broker.conf" -d
sleep 1

echo "=== [2/4] HTTP dashboard server on :8080 ==="
cd "$ROOT/dashboard"
nohup python3 -m http.server 8080 >"$RUN/http.log" 2>&1 &
sleep 1

echo "=== [3/4] level bridge (simulate) -> 127.0.0.1:1883 ==="
nohup "$ROOT/level/venv/bin/python" "$ROOT/level/level_bridge.py" \
  --simulate --interval 2 --broker 127.0.0.1 --port 1883 >"$RUN/bridge.log" 2>&1 &
sleep 3

echo "=== [4/4] verify ==="
echo "-- listeners --"
ss -ltn | grep -E ":1883|:9003|:8080" || echo "WARN: a listener is missing"
echo "-- dashboard http status --"
curl -s -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1:8080/
echo "-- last bridge publish --"
tail -n 2 "$RUN/bridge.log"
echo "-- retained level message on broker --"
timeout 3 mosquitto_sub -h 127.0.0.1 -p 1883 -t watermeter/level -C 1 2>&1 || echo "(none yet)"
IP=$(hostname -I | awk '{print $1}')
echo ""
echo "=== DASHBOARD UP ==="
echo "Open:  http://$IP:8080/?ws=9003"
