import json
import unittest
from types import SimpleNamespace

from agent.llm_agent import LLMAgent


def completion(message):
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeCompletions:
    def __init__(self, responses):
        self.responses = iter(responses)

    def create(self, **_kwargs):
        return next(self.responses)


class FakeClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=FakeCompletions(responses))


class AgentTests(unittest.TestCase):
    def test_detailed_result_exposes_speech_for_voice_clients(self):
        client = FakeClient(
            [
                completion(SimpleNamespace(
                    content=json.dumps({
                        "action": "speak",
                        "arguments": {
                            "text": "Welcome to exhibit 1."
                        }
                    }),
                    tool_calls=[]
                )),
                completion(SimpleNamespace(
                    content=json.dumps({
                        "action": "final",
                        "reply": "Welcome to exhibit 1."
                    }),
                    tool_calls=[]
                )),
            ]
        )

        agent = LLMAgent(client=client)

        result = agent.handle_detailed(
            "请语音播报：Welcome to exhibit 1."
        )

        self.assertEqual(result.reply, "Welcome to exhibit 1.")
        self.assertEqual(result.speech, ["Welcome to exhibit 1."])
        self.assertEqual(result.tool_calls[0]["name"], "speak")
        tool_result = result.tool_calls[0]["result"]
        print("Speech tool result:", tool_result)
        self.assertIs(tool_result.get("success"), True, tool_result)

    def test_prompt_and_runtime_state_are_english(self):
        agent = LLMAgent(client=FakeClient([]))

        self.assertIn("exhibition-hall robot", agent.system_prompt)
        self.assertIn("Authoritative robot state", agent.build_request_messages()[-1]["content"])


if __name__ == "__main__":
    unittest.main()
