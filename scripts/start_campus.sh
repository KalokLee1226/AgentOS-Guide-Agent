#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

export AGENTOS_HOST="${AGENTOS_HOST:-192.168.20.173}"
export AGENTOS_REQUIRE_AUTH=true
export AGENTOS_API_KEY="$(cat .agentos_api_key)"

if [ -z "$AGENTOS_API_KEY" ]; then
    echo "[FAIL] API key missing"
    exit 1
fi

exec ./scripts/start_all.sh "${1:-mock}"
