import os
import time
from pathlib import Path

import httpx

from client import AgentOSClient


BASE = os.getenv(
    "AGENTOS_BASE_URL",
    "http://127.0.0.1:8073"
)

KEY = Path(".agentos_api_key").read_text().strip()

NAV = "http://127.0.0.1:19090"

# Only run this demo against the simulation environment.
# BASE can be configured for different deployments.

with httpx.Client(
    timeout=10,
    trust_env=False
) as check_client:

    health = check_client.get(NAV + "/health")
    health.raise_for_status()

    assert health.json()["mode"] == "simulation"

    fault = check_client.get(NAV + "/mock/fault")
    fault.raise_for_status()

    assert fault.json()["mode"] == "none"


def show(result):
    print("Reply:", result.get("reply"))
    print("State:", result.get("state"))


with AgentOSClient(
    base_url=BASE,
    api_key=KEY
) as agent:

    print("Session:", agent.session_id)

    try:

        print("\n===== TEST 1: CONNECTION =====")

        print(agent.health())
        print("[PASS] AgentOS connected")


        print("\n===== TEST 2: VISITOR DETECTED =====")

        result = agent.visitor_detected()
        show(result)

        assert result["accepted"] is True
        assert result["state"]["guide_state"] == "greeting"

        speech_id = result["state"]["pending_speech_id"]
        assert speech_id

        print("[PASS] Greeting generated")


        print("\n===== TEST 3: GREETING FINISHED =====")

        # Simulated TTS completion.
        result = agent.speech_finished(speech_id)

        assert result["accepted"] is True
        assert result["state"]["guide_state"] == "waiting"

        print("[PASS] Waiting for user")


        print("\n===== TEST 4: VOICE GUIDANCE =====")

        start = time.monotonic()

        result = agent.voice(
            "带我去二号展品，到达后介绍一下。"
        )

        show(result)

        assert result["state"]["current_poi"] == "exhibit_2"
        assert result["state"]["navigation_status"] == "arrived"
        assert result["state"]["stop_confirmed"] is True
        assert result["state"]["guide_state"] == "explaining"

        speech_id = result["state"]["pending_speech_id"]
        assert speech_id

        print("Time:", round(time.monotonic() - start, 3))
        print("[PASS] Navigation and explanation")


        print("\n===== TEST 5: EXPLANATION FINISHED =====")

        # Simulated TTS completion.
        result = agent.speech_finished(speech_id)

        assert result["accepted"] is True
        assert result["state"]["guide_state"] == "waiting"

        print("[PASS] Explanation completed")


        print("\n===== TEST 6: VISION =====")

        result = agent.vision(
            "/home/nvidia/test.jpg",
            "请描述图片中的主要内容。"
        )

        show(result)

        assert "猫" in result["reply"]

        assert not any(
            t["name"] in {
                "navigate_to",
                "cancel_navigation"
            }
            for t in result["tool_calls"]
        )

        print("[PASS] Vision integration")


        print("\n===== TEST 7: SESSION STATE =====")

        print(agent.state())
        print("[PASS] Session state retrieved")


        print("\n===== TEST 8: STOP =====")

        result = agent.stop()

        assert result["success"] is True
        assert result["result"]["stop_confirmed"] is True

        print("[PASS] Navigation stop confirmed")

    finally:

        result = agent.stop()

        assert result["success"] is True
        assert result["result"]["stop_confirmed"] is True

        agent.reset_session()

        print("[OK] Test session cleaned up")


print("\nALL CLIENT INTEGRATION TESTS PASSED")
