import time
from threading import Event
from typing import Callable


class TaskManager:
    """AgentOS 异步导航任务监控组件。"""

    def __init__(
        self,
        poll_interval: float = 1.0,
        timeout: float = 120.0
    ):
        self.poll_interval = poll_interval
        self.timeout = timeout

    def wait_for_navigation(
        self,
        task_id: str,
        target_poi: str,
        get_status: Callable,
        cancel_event: Event | None = None
    ) -> dict:

        started_at = time.monotonic()

        print(f"[TaskManager] Tracking task: {task_id}")
        print(f"[TaskManager] Target: {target_poi}")

        while time.monotonic() - started_at < self.timeout:

            if cancel_event and cancel_event.is_set():
                return {
                    "success": False,
                    "status": "cancelled",
                    "error": "Task monitoring cancelled"
                }

            result = get_status()

            if not isinstance(result, dict):
                return {
                    "success": False,
                    "status": "unknown",
                    "error": "Invalid navigation response"
                }

            status = result.get("status")

            print(f"[TaskManager] Navigation: {status}")

            if not result.get("success"):
                return result

            if result.get("task_id") != task_id:
                return {
                    "success": False,
                    "status": "unknown",
                    "error_code": "TASK_MISMATCH",
                    "error": "Navigation task ID mismatch"
                }

            if status == "arrived":
                if (
                    result.get("current_poi") == target_poi
                    and result.get("stop_confirmed") is True
                ):
                    print("[TaskManager] Arrival confirmed")
                    return result

                return {
                    "success": False,
                    "status": "unknown",
                    "error": "Arrival could not be confirmed"
                }

            if status != "navigating":
                return {
                    **result,
                    "success": False,
                    "error": "Navigation did not complete"
                }

            if cancel_event:
                cancel_event.wait(self.poll_interval)
            else:
                time.sleep(self.poll_interval)

        return {
            "success": False,
            "status": "unknown",
            "error_code": "NAVIGATION_TIMEOUT",
            "error": "Navigation monitoring timed out",
            "task_id": task_id
        }
