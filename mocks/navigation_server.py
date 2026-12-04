from fastapi import FastAPI
from pydantic import BaseModel
from threading import RLock
from uuid import uuid4
import time

app = FastAPI(title="Mock Navigation Service")
lock = RLock()

state = {
    "task_id": None,
    "point_id": None,
    "status": "idle",
    "started_at": None
}

NAVIGATION_DURATION = 8
VALID_POINTS = {"P1", "P2", "P3"}


class GoalRequest(BaseModel):
    point_id: str


def refresh_state():
    if state["status"] == "navigating":
        elapsed = time.monotonic() - state["started_at"]

        if elapsed >= NAVIGATION_DURATION:
            state["status"] = "arrived"


def snapshot():
    refresh_state()

    moving = state["status"] == "navigating"

    return {
        "ok": True,
        "task_id": state["task_id"],
        "point_id": state["point_id"],
        "status": state["status"],
        "localized": True,
        "can_start": not moving,
        "stop_confirmed": not moving
    }


@app.get("/health")
def health():
    return {
        "ok": True,
        "service": "mock_navigation",
        "mode": "simulation"
    }


@app.post("/api/nav/goal")
def start_navigation(req: GoalRequest):

    with lock:
        refresh_state()

        if req.point_id not in VALID_POINTS:
            return {
                "ok": False,
                "code": "INVALID_POINT",
                "message": "目标点不存在"
            }

        if state["status"] == "navigating":
            return {
                "ok": False,
                "code": "BUSY",
                "message": "正在执行导航任务"
            }

        state.update({
            "task_id": str(uuid4()),
            "point_id": req.point_id,
            "status": "navigating",
            "started_at": time.monotonic()
        })

        print(f"[MOCK NAV] Start: {req.point_id}")

        return snapshot()


@app.get("/api/nav/status")
def get_status():
    with lock:
        return snapshot()


@app.post("/api/nav/stop")
def stop_navigation():

    with lock:
        state.update({
            "task_id": None,
            "point_id": None,
            "status": "idle",
            "started_at": None
        })

        print("[MOCK NAV] Stopped")

        return snapshot()
