#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-mock}"

export LLM_BASE_URL=http://127.0.0.1:8002/v1
export LLM_MODEL=/models/Qwen3-Omni
export ROBOT_BACKEND=navigation
export AGENT_AUTO_WAIT_NAVIGATION=true
export SPEECH_SERVICE_URL="${SPEECH_SERVICE_URL:-}"

case "$MODE" in
    mock)
        export NAVIGATION_BASE_URL=http://127.0.0.1:19090
        export NAVIGATION_MOTION_ENABLED=true
        export SPEECH_SERVICE_URL=""
        ;;
    real)
        export NAVIGATION_BASE_URL="${NAVIGATION_BASE_URL:-http://127.0.0.1:18091}"
        export NAVIGATION_MOTION_ENABLED="${NAVIGATION_MOTION_ENABLED:-false}"
        ;;
    *)
        echo "Usage: $0 [mock|real]"
        exit 1
        ;;
esac

echo "===== AgentOS Startup ====="
echo "Mode: $MODE"
echo "LLM: $LLM_BASE_URL"
echo "Navigation: $NAVIGATION_BASE_URL"
echo "Motion enabled: $NAVIGATION_MOTION_ENABLED"

exec .venv/bin/python -m uvicorn api_server:app \
    --host "${AGENTOS_HOST:-127.0.0.1}" \
    --port "${AGENTOS_PORT:-8073}"
