#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

export AGENTOS_PORT="${AGENTOS_PORT:-8073}"
echo "===== Stopping AgentOS Mock System ====="

PID="$(pgrep -f "^.venv/bin/python -m uvicorn api_server:app --host .* --port ${AGENTOS_PORT}$" || true)"

if [[ ! "$PID" =~ ^[0-9]+$ ]]; then
    echo "[FAIL] Cannot identify unique AgentOS process"
    exit 1
fi

if ! .venv/bin/python - "$PID" <<'CHECK'
import sys
from pathlib import Path

pid = sys.argv[1]

env = Path(f"/proc/{pid}/environ").read_bytes().split(b"\x00")

expected = b"NAVIGATION_BASE_URL=http://127.0.0.1:19090"

if expected not in env:
    print("[FAIL] Navigation backend is not mock")
    sys.exit(1)

print("[OK] Navigation backend verified")
CHECK
then
    echo "[FAIL] AgentOS mock mode not confirmed"
    exit 1
fi

echo "[OK] AgentOS mock mode confirmed"


.venv/bin/python - <<'PY'
import os
import httpx
from pathlib import Path

host = os.getenv("AGENTOS_HOST", "127.0.0.1")
port = os.getenv("AGENTOS_PORT", "8073")
base = f"http://{host}:{port}"

with httpx.Client(timeout=15, trust_env=False) as client:

    health = client.get(
        "http://127.0.0.1:19090/health"
    )
    health.raise_for_status()

    assert health.json().get("mode") == "simulation", \
        "Mock navigation not confirmed"

    key = Path(".agentos_api_key").read_text().strip()

    headers = {"X-API-Key": key}

    r = client.post(
        base + "/v1/navigation/stop",
        headers=headers
    )

    r.raise_for_status()
    data = r.json()

    assert data.get("success") is True, data

    assert data.get("result", {}).get(
        "stop_confirmed"
    ) is True, data

    print("[OK] AgentOS navigation stop confirmed")

PY

kill -TERM "$PID"

sleep 2

if ss -lntH "sport = :${AGENTOS_PORT}" | grep -q .; then
    echo "[FAIL] AgentOS port still occupied"
    exit 1
fi

echo "[OK] AgentOS stopped"

pkill -TERM -f '^.venv/bin/python -m uvicorn mocks.navigation_server:app --host 127.0.0.1 --port 19090$' || true

sleep 2

if ss -lntH 'sport = :19090' | grep -q .; then
    echo "[FAIL] Mock navigation port still occupied"
    exit 1
fi

echo "[OK] Mock navigation stopped"

docker stop agentos-omni-thinker >/dev/null

echo "[OK] Qwen3-Omni stopped"
echo "===== ALL SERVICES STOPPED ====="
