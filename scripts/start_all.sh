#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-mock}"

case "$MODE" in
    mock|real) ;;
    *) echo "Usage: $0 [mock|real]"; exit 1 ;;
esac

mkdir -p logs

echo "===== Starting AgentOS System ====="
echo "Mode: $MODE"

echo "[1/3] Starting model..."
docker start agentos-omni-thinker >/dev/null

echo "Checking model readiness..."

READY=false

for i in $(seq 1 180); do
    if curl --noproxy '*' -fsS --max-time 3 \
        http://127.0.0.1:8002/v1/models >/dev/null; then
        READY=true
        break
    fi
    sleep 2
done

if [ "$READY" != "true" ]; then
    echo "[FAIL] Model startup timeout"
    exit 1
fi

echo "[OK] Model ready"

echo "[2/3] Checking navigation..."

if [ "$MODE" = "mock" ]; then
    if ! curl --noproxy '*' -fsS --max-time 3 \
        http://127.0.0.1:19090/health >/dev/null; then

        nohup .venv/bin/python -m uvicorn \
            mocks.navigation_server:app \
            --host 127.0.0.1 \
            --port 19090 \
            > logs/mock_navigation.log 2>&1 &

        sleep 2
    fi

    curl --noproxy '*' -fsS --max-time 5 \
        http://127.0.0.1:19090/health >/dev/null

    echo "[OK] Mock navigation ready"
else
    curl --noproxy '*' -fsS --max-time 5 \
        "${NAVIGATION_BASE_URL:-http://127.0.0.1:18090}/api/nav/status" \
        >/dev/null

    echo "[OK] Navigation endpoint reachable"
    echo "[INFO] Real motion disabled by default"
fi

echo "[3/3] Starting AgentOS..."

if ss -lntH 'sport = :8000' | grep -q .; then
    echo "[INFO] Port 8000 already occupied"
    echo "Please stop the existing AgentOS before restarting."
    exit 1
fi

exec ./scripts/start_agent.sh "$MODE"
