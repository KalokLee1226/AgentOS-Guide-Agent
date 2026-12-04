#!/usr/bin/env bash

MODE="${1:-mock}"

check() {
    if curl --noproxy '*' -fsS --max-time 5 "$2" >/dev/null; then
        echo "[OK] $1"
    else
        echo "[FAIL] $1"
        return 1
    fi
}

echo "===== AgentOS Service Check ====="

FAILED=0

check "Qwen3-Omni" \
http://127.0.0.1:8002/v1/models || FAILED=1

check "AgentOS API" \
http://127.0.0.1:8000/ || FAILED=1

if [ "$MODE" = "mock" ]; then
    check "Mock Navigation" \
    http://127.0.0.1:19090/health || FAILED=1
else
    check "Real Navigation" \
    "${NAVIGATION_BASE_URL:-http://127.0.0.1:18090}/api/nav/status" || FAILED=1
fi

if [ "$FAILED" -eq 0 ]; then
    echo "===== ALL SERVICES READY ====="
else
    echo "===== CHECK FAILED ====="
fi

exit "$FAILED"
