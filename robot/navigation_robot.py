import json
import os
from pathlib import Path
from threading import RLock

import httpx

from robot.base import RobotAdapter


class NavigationRobot(RobotAdapter):

    VALID_STATUS = {
        "waiting_localization",
        "idle",
        "navigating",
        "arrived",
        "blocked",
        "failed",
    }

    def __init__(self):

        self.base_url = os.getenv(
            "NAVIGATION_BASE_URL",
            "http://192.168.31.47:8090"
        ).rstrip("/")

        self.timeout = float(
            os.getenv("NAVIGATION_TIMEOUT", "10")
        )

        root = Path(__file__).resolve().parent.parent

        self.poi_mapping = json.loads(
            (root / "config/poi_mapping.json")
            .read_text(encoding="utf-8")
        )

        self.client = httpx.Client(
            timeout=self.timeout,
            trust_env=False,
            headers={
                "Content-Type": "application/json"
            }
        )

        self.lock = RLock()

        self.task_id = None
        self.completed_task_id = None
        self.start_uncertain = False
        self.target_poi = None
        self.current_poi = None

        # Offline testing is enabled by default.
        self.motion_enabled = (
            os.getenv("NAVIGATION_MOTION_ENABLED", "false")
            .lower() == "true"
        )

    def _error(self, code, message, status="unknown"):

        return {
            "success": False,
            "status": status,
            "error_code": code,
            "error": message,
            "task_id": self.task_id,
            "target_poi": self.target_poi,
            "current_poi": self.current_poi
        }

    def _request(self, method, path, **kwargs):

        try:
            response = self.client.request(
                method,
                self.base_url + path,
                **kwargs
            )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Invalid response")

            if type(data.get("ok")) is not bool:
                raise ValueError("Missing valid ok field")

            if data["ok"] is not True:
                return self._error(
                    data.get("code", "NAVIGATION_ERROR"),
                    data.get("message", "导航请求失败")
                )

            if data.get("status") not in self.VALID_STATUS:
                raise ValueError("Invalid navigation status")

            return {
                **data,
                "success": True
            }

        except (httpx.HTTPError, ValueError) as exc:

            return self._error(
                "COMMUNICATION_ERROR",
                str(exc)
            )

    def navigate_to(self, poi_id):

        with self.lock:

            if poi_id not in self.poi_mapping:
                return self._error(
                    "INVALID_POI",
                    "目标点不存在"
                )

            if not self.motion_enabled:
                return self._error(
                    "MOTION_DISABLED",
                    "真实运动尚未授权"
                )

            if self.start_uncertain:
                return self._error(
                    "START_UNCONFIRMED",
                    "上次启动结果未确认，请先确认停止状态"
                )

            status = self.get_status()

            if not status.get("success"):
                return status

            if status.get("localized") is not True:
                return self._error(
                    "NOT_LOCALIZED",
                    "机器人尚未完成重定位",
                    "waiting_localization"
                )

            if (
                self.task_id is not None
                or status.get("can_start") is not True
                or status.get("status") == "navigating"
            ):
                return self._error(
                    "NOT_READY",
                    "机器人当前不可启动新导航任务",
                    status.get("status", "unknown")
                )

            point_id = self.poi_mapping[poi_id]

            self.start_uncertain = True

            result = self._request(
                "POST",
                "/api/nav/goal",
                json={"point_id": point_id}
            )

            if result.get("success"):

                if (
                    not result.get("task_id")
                    or result.get("point_id") != point_id
                    or result.get("status") != "navigating"
                ):
                    return self._error(
                        "INVALID_START_RESPONSE",
                        "启动结果不明确，请查询真实状态"
                    )

                self.task_id = result["task_id"]
                self.target_poi = poi_id
                self.completed_task_id = None
                self.start_uncertain = False

            return {
                **result,
                "poi_id": poi_id,
                "current_poi": self.current_poi
            }

    def get_status(self):

        with self.lock:

            result = self._request(
                "GET",
                "/api/nav/status"
            )

            if not result.get("success"):
                return result

            status = result.get("status")
            remote_task = result.get("task_id")
            point_id = result.get("point_id")

            reverse_mapping = {
                value: key
                for key, value in self.poi_mapping.items()
            }

            remote_poi = reverse_mapping.get(point_id)

            if (
                self.task_id
                and remote_task != self.task_id
                and not (
                    status == "idle"
                    and remote_task is None
                    and result.get("stop_confirmed") is True
                )
            ):
                return self._error(
                    "TASK_MISMATCH",
                    "导航任务编号不一致，需要确认现场状态"
                )

            if remote_task and status == "navigating":
                self.task_id = remote_task
                self.target_poi = remote_poi

            confirmed = (
                result.get("stop_confirmed") is True
            )

            if status == "arrived":

                if (
                    confirmed
                    and self.task_id
                    and remote_task == self.task_id
                    and remote_poi == self.target_poi
                    and remote_poi is not None
                ):
                    self.current_poi = remote_poi
                    self.completed_task_id = remote_task
                    self.task_id = None

                elif (
                    confirmed
                    and self.completed_task_id is not None
                    and remote_task == self.completed_task_id
                    and remote_poi == self.current_poi
                ):
                    status = "arrived"

                else:
                    status = "unknown"

            elif status in {"idle", "failed"}:

                if confirmed:
                    self.task_id = None

            return {
                **result,
                "status": status,
                "target_poi": self.target_poi,
                "current_poi": self.current_poi
            }

    def stop(self):

        with self.lock:

            if not self.motion_enabled:
                return self._error(
                    "MOTION_DISABLED",
                    "真实控制尚未授权"
                )

            self.start_uncertain = True

            result = self._request(
                "POST",
                "/api/nav/stop",
                json={}
            )

            if not result.get("success"):
                return result

            if (
                result.get("status") == "idle"
                and result.get("stop_confirmed") is True
            ):
                self.task_id = None
                self.completed_task_id = None
                self.start_uncertain = False

                return {
                    **result,
                    "status": "stopped",
                    "current_poi": self.current_poi
                }

            return {
                **result,
                "success": False,
                "status": "unknown",
                "message": "停止结果尚未确认"
            }

    def speak(self, text):

        return {
            "success": False,
            "error_code": "SPEECH_NOT_CONFIGURED",
            "error": "当前导航后端不负责语音播报"
        }
