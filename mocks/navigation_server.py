from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from threading import RLock
from uuid import uuid4
import time
from typing import Literal

app = FastAPI(title="Mock Navigation Service")
lock = RLock()

state = {
    "task_id": None,
    "point_id": None,
    "status": "idle",
    "started_at": None
}

# MOCK_FAULT_INJECTION_V1
fault = {"mode": "none"}

NAVIGATION_DURATION = 8
VALID_POINTS = {"P1", "P2", "P3"}


class GoalRequest(BaseModel):
    point_id: str


def refresh_state():
    if state["status"] == "navigating":
        elapsed = time.monotonic() - state["started_at"]

        if fault["mode"] == "blocked" and elapsed >= 2:
            state["status"] = "blocked"

        elif elapsed >= NAVIGATION_DURATION:
            state["status"] = "arrived"


def snapshot():
    refresh_state()

    moving = state["status"] == "navigating"

    return {
        "ok": True,
        "task_id": state["task_id"],
        "point_id": state["point_id"],
        "status": state["status"],
        "localized": fault["mode"] != "not_localized",
        "can_start": (
            not moving
            and state["status"] != "blocked"
            and fault["mode"] != "not_localized"
        ),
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

        if fault["mode"] == "not_localized":
            return {
                "ok": False,
                "code": "NOT_LOCALIZED",
                "message": "机器人定位不可用"
            }

        if state["status"] == "blocked":
            return {
                "ok": False,
                "code": "BLOCKED",
                "message": "导航受阻，需要先停止"
            }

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
        if fault["mode"] == "status_error":
            raise HTTPException(
                status_code=503,
                detail="Simulated navigation communication failure"
            )

        return snapshot()


@app.post("/api/nav/stop")
def stop_navigation():

    with lock:
        if fault["mode"] == "stop_error":
            raise HTTPException(
                status_code=503,
                detail="Simulated navigation stop failure"
            )

        state.update({
            "task_id": None,
            "point_id": None,
            "status": "idle",
            "started_at": None
        })

        print("[MOCK NAV] Stopped")

        return snapshot()


class FaultRequest(BaseModel):
    mode: Literal[
        "none",
        "blocked",
        "status_error",
        "stop_error",
        "not_localized"
    ]


@app.post("/mock/fault")
def configure_fault(req: FaultRequest):
    with lock:
        fault["mode"] = req.mode
        print(f"[MOCK NAV] Fault mode: {req.mode}")
        return {"ok": True, "mode": fault["mode"]}


@app.get("/mock/fault")
def get_fault():
    with lock:
        return dict(fault)
