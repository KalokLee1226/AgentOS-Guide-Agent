#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-mock}"
HOST="${AGENTOS_HOST:-127.0.0.1}"
PORT="${AGENTOS_PORT:-8073}"

case "$MODE" in
    mock|real) ;;
    *) echo "Usage: $0 [mock|real]"; exit 1 ;;
esac

FAILED=0

check() {
    local NAME="$1"
    local URL="$2"
    shift 2

    if curl --noproxy '*' -fsS --max-time 5 \
        "$@" "$URL" >/dev/null 2>&1; then
        echo "[OK] $NAME"
    else
        echo "[FAIL] $NAME"
        FAILED=1
    fi
}

echo "===== AgentOS Service Check ====="
echo "Mode: $MODE"
echo "Host: $HOST"

check "Qwen3-Omni" \
    http://127.0.0.1:8002/v1/models

if [ -s .agentos_api_key ]; then

    KEY="$(cat .agentos_api_key)"

    check "AgentOS API" \
        "http://${HOST}:${PORT}/" \
        -H "X-API-Key: ${KEY}"

else

    echo "[FAIL] AgentOS API key missing"
    FAILED=1

fi

if [ "$MODE" = "mock" ]; then

    check "Mock Navigation" \
        http://127.0.0.1:19090/health

else

    check "Real Navigation" \
        "${NAVIGATION_BASE_URL:-http://127.0.0.1:18091}/api/nav/status"

fi

if [ "$FAILED" -eq 0 ]; then
    echo "===== ALL SERVICES READY ====="
else
    echo "===== CHECK FAILED ====="
fi

exit "$FAILED"
