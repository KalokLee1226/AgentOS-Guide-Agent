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

START_TIME=$SECONDS
MODEL_START_TIMEOUT="${MODEL_START_TIMEOUT:-900}"

while (( SECONDS - START_TIME < MODEL_START_TIMEOUT )); do
    if curl --noproxy '*' -fsS --max-time 3 \
        http://127.0.0.1:8002/v1/models >/dev/null 2>&1; then
        READY=true
        break
    fi
    if ! docker inspect -f '{{.State.Running}}' \
        agentos-omni-thinker 2>/dev/null | grep -qx true; then

        echo "[FAIL] Model container exited"
        docker logs --tail 30 agentos-omni-thinker
        exit 1
    fi

    sleep 3
done

if [ "$READY" != "true" ]; then
    echo "[FAIL] Model startup timeout"
    docker logs --tail 30 agentos-omni-thinker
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
        "${NAVIGATION_BASE_URL:-http://127.0.0.1:18091}/api/nav/status" \
        >/dev/null

    echo "[OK] Navigation endpoint reachable"
    echo "[INFO] Real motion disabled by default"
fi

echo "[3/3] Starting AgentOS..."

if ss -lntH "sport = :${AGENTOS_PORT:-8073}" | grep -q .; then
    echo "[INFO] Port ${AGENTOS_PORT:-8073} already occupied"
    echo "Please stop the existing AgentOS before restarting."
    exit 1
fi

exec ./scripts/start_agent.sh "$MODE"
