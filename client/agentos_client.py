import os
import base64
import mimetypes
from pathlib import Path
from uuid import uuid4

import httpx


class AgentOSClient:
    """AgentOS unified integration client."""

    def __init__(
        self,
        base_url=None,
        api_key=None,
        session_id=None,
        timeout=180
    ):
        self.base_url = (
            base_url
            or os.getenv(
                "AGENTOS_BASE_URL",
                "http://10.108.17.192:8073"
            )
        ).rstrip("/")

        self.api_key = (
            api_key or os.getenv("AGENTOS_API_KEY")
        )

        if not self.api_key:
            raise ValueError("AgentOS API key is required")

        self.session_id = (
            session_id or f"visitor-{uuid4().hex}"
        )

        self.client = httpx.Client(
            timeout=timeout,
            trust_env=False,
            headers={
                "X-API-Key": self.api_key,
                "Content-Type": "application/json"
            }
        )

    def _request(self, method, path, **kwargs):
        response = self.client.request(
            method,
            self.base_url + path,
            **kwargs
        )

        response.raise_for_status()

        if response.status_code == 204:
            return {"success": True}

        return response.json()

    def health(self):
        return self._request("GET", "/")

    def chat(self, message):
        return self._request(
            "POST",
            "/v1/chat",
            json={
                "session_id": self.session_id,
                "message": message
            }
        )

    def voice(self, transcript):
        return self._request(
            "POST",
            "/v1/voice/transcripts",
            json={
                "session_id": self.session_id,
                "transcript": transcript
            }
        )

    def vision(
        self,
        image_path,
        message="请描述这张图片。"
    ):
        path = Path(image_path)

        mime_type = mimetypes.guess_type(str(path))[0]

        if mime_type not in {
            "image/jpeg",
            "image/png",
            "image/webp"
        }:
            raise ValueError("Unsupported image format")

        return self.vision_bytes(
            path.read_bytes(),
            mime_type,
            message
        )

    def vision_bytes(
        self,
        image_bytes,
        mime_type="image/jpeg",
        message="请描述这张图片。"
    ):
        if mime_type not in {
            "image/jpeg",
            "image/png",
            "image/webp"
        }:
            raise ValueError("Unsupported image format")

        if not image_bytes:
            raise ValueError("Image is empty")

        if len(image_bytes) > 10 * 1024 * 1024:
            raise ValueError("Image exceeds 10 MB")

        image_base64 = base64.b64encode(
            image_bytes
        ).decode("ascii")

        return self._request(
            "POST",
            "/v1/vision/analyze",
            json={
                "session_id": self.session_id,
                "image_base64": image_base64,
                "mime_type": mime_type,
                "message": message
            }
        )

    def visitor_detected(self, event_id=None):
        return self._request(
            "POST",
            "/v1/guide/events",
            json={
                "session_id": self.session_id,
                "event_id": event_id or uuid4().hex,
                "event_type": "visitor_detected"
            }
        )

    def speech_finished(self, speech_id, event_id=None):
        if not speech_id:
            raise ValueError("Speech ID is required")

        return self._request(
            "POST",
            "/v1/guide/events",
            json={
                "session_id": self.session_id,
                "event_id": event_id or uuid4().hex,
                "event_type": "speech_finished",
                "speech_id": speech_id
            }
        )

    def state(self):
        return self._request(
            "GET",
            f"/v1/sessions/{self.session_id}/state"
        )

    def stop(self):
        return self._request(
            "POST",
            "/v1/navigation/stop"
        )

    def reset_session(self):
        result = self._request(
            "DELETE",
            f"/v1/sessions/{self.session_id}"
        )

        self.session_id = f"visitor-{uuid4().hex}"

        return result

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
