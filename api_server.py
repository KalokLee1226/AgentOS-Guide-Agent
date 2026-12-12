import base64
import binascii
import io
import logging

from threading import Lock, RLock
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
from PIL import Image, ImageOps, UnidentifiedImageError

from agent.llm_agent import (
    LLMAgent,
    NAVIGATION_COMMAND_LOCK
)
from agent.toolkit import execute_tool


# ==========================================
# 基础配置
# ==========================================

API_VERSION = "1.0.0-rc.2"

logger = logging.getLogger(__name__)

# 允许的图片格式
ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}

# 图片最大 10 MB
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Omni 当前 max_model_len=2048
# 图片最长边限制为 640 像素
MAX_IMAGE_SIDE = 640

# 图片最大像素数量，防止超大图片耗尽内存
MAX_IMAGE_PIXELS = 25_000_000


# ==========================================
# FastAPI 应用
# ==========================================

app = FastAPI(
    title="AgentOS Guide Agent API",
    version=API_VERSION,
    description=(
        "Session-based HTTP API for "
        "text, voice, vision and robot clients."
    ),
)


# ==========================================
# 请求数据模型
# ==========================================

class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=4000
    )

    session_id: str | None = Field(
        default=None,
        max_length=128
    )

    source: Literal[
        "text",
        "voice",
        "robot",
        "other"
    ] = "text"


class VoiceTranscriptRequest(BaseModel):

    transcript: str = Field(
        min_length=1,
        max_length=4000
    )

    session_id: str | None = Field(
        default=None,
        max_length=128
    )


# ==========================================
# 视觉请求模型
# ==========================================

class VisionRequest(BaseModel):

    """
    图像理解请求。

    image_base64:
        图片的 Base64 编码内容。

    mime_type:
        image/jpeg
        image/png
        image/webp

    message:
        用户对图片提出的问题。

    session_id:
        可选会话 ID。
        相同 ID 可以保持对话上下文。
    """

    message: str = Field(
        default="请描述这张图片。",
        min_length=1,
        max_length=4000
    )

    image_base64: str = Field(
        min_length=1,
        max_length=14 * 1024 * 1024
    )

    mime_type: Literal[
        "image/jpeg",
        "image/png",
        "image/webp"
    ] = "image/jpeg"

    session_id: str | None = Field(
        default=None,
        max_length=128
    )


# ==========================================
# 响应数据模型
# ==========================================

class AgentResponse(BaseModel):

    session_id: str

    reply: str

    speech: list[str]

    tool_calls: list[dict[str, Any]]

    state: dict[str, Any]


# ==========================================
# Agent 会话
# ==========================================

class AgentSession:

    def __init__(self):

        self.agent = LLMAgent()
        self.guide_event_ids = set()

        self.lock = Lock()


# ==========================================
# 会话管理
# ==========================================

class SessionStore:

    def __init__(self):

        self._sessions: dict[
            str,
            AgentSession
        ] = {}

        self._lock = RLock()

    def get_or_create(
        self,
        session_id: str | None = None
    ):

        resolved_id = (
            session_id or str(uuid4())
        )

        with self._lock:

            session = self._sessions.setdefault(
                resolved_id,
                AgentSession()
            )

        return resolved_id, session

    def get(
        self,
        session_id: str
    ):

        with self._lock:

            return self._sessions.get(
                session_id
            )

    def delete(
        self,
        session_id: str
    ) -> bool:

        with self._lock:

            return (
                self._sessions.pop(
                    session_id,
                    None
                ) is not None
            )


sessions = SessionStore()


# ==========================================
# 构造统一响应
# ==========================================

def build_agent_response(
    session_id: str,
    result
) -> AgentResponse:

    return AgentResponse(
        session_id=session_id,
        reply=result.reply,
        speech=result.speech,
        tool_calls=result.tool_calls,
        state=result.state,
    )


# ==========================================
# Agent 执行
# ==========================================

NAVIGATION_SWITCH_LOCK = Lock()
NAVIGATION_REQUEST_EPOCH = 0


def run_agent(
    message: str,
    session_id: str | None,
    image_url: str | None = None,
    switch_epoch: int | None = None,
    guide_voice: bool = False
) -> AgentResponse:

    resolved_id, session = (
        sessions.get_or_create(
            session_id
        )
    )

    with NAVIGATION_COMMAND_LOCK:
        request_epoch = NAVIGATION_REQUEST_EPOCH

        if NAVIGATION_SWITCH_LOCK.locked() and switch_epoch is None:
            return AgentResponse(
                session_id=resolved_id,
                reply="正在切换导览任务，请稍后重新发出指令。",
                speech=[],
                tool_calls=[],
                state=session.agent.state.to_dict()
            )

    try:

        # 防止同一个会话并发修改历史
        with session.lock:

            with NAVIGATION_COMMAND_LOCK:

                expected_epoch = (
                    switch_epoch if switch_epoch is not None
                    else request_epoch
                )

                if (
                    expected_epoch != NAVIGATION_REQUEST_EPOCH
                    or (
                        NAVIGATION_SWITCH_LOCK.locked()
                        and switch_epoch is None
                    )
                ):
                    return AgentResponse(
                        session_id=resolved_id,
                        reply="该请求已被新的停止或切换指令取消。",
                        speech=[],
                        tool_calls=[],
                        state=session.agent.state.to_dict()
                    )

                session.agent.navigation_stop_result = None
                session.agent.navigation_cancel_event.clear()

                guide_state = session.agent.state

                if guide_voice:
                    import re

                    normalized = re.sub(
                        r"[\\s，。！？、,.!?]+",
                        "",
                        message
                    )

                    if (
                        guide_state.guide_phase == "arrived"
                        and normalized in {
                            "好的", "好", "可以", "介绍一下",
                            "请介绍一下", "需要", "是的"
                        }
                        and guide_state.current_poi
                        and guide_state.navigation_status == "arrived"
                        and guide_state.stop_confirmed is True
                    ):
                        poi = guide_state.current_poi

                        knowledge = execute_tool(
                            "query_knowledge",
                            {"poi_id": poi}
                        )

                        if knowledge.get("success") is True:
                            reply = (
                                knowledge.get("name", "")
                                + "。"
                                + knowledge.get("description", "")
                            )

                            guide_state.guide_phase = "explaining"
                            guide_state.pending_speech_id = str(uuid4())

                            return AgentResponse(
                                session_id=resolved_id,
                                reply=reply,
                                speech=[],
                                tool_calls=[{
                                    "name": "query_knowledge",
                                    "arguments": {"poi_id": poi},
                                    "result": knowledge
                                }],
                                state=guide_state.to_dict()
                            )

                    guide_state.guide_phase = None
                    guide_state.pending_speech_id = None

            result = (
                session.agent.handle_detailed(
                    message,
                    image_url=image_url
                )
            )

            if guide_voice:
                with NAVIGATION_COMMAND_LOCK:
                    guide_state = session.agent.state

                    if (
                        not session.agent.navigation_cancel_event.is_set()
                        and guide_state.navigation_status == "arrived"
                        and guide_state.stop_confirmed is True
                        and guide_state.current_poi
                    ):
                        arrived = any(
                            t["name"] in {
                                "navigate_to", "wait_for_navigation"
                            }
                            and t["result"].get("success") is True
                            and t["result"].get("status") == "arrived"
                            for t in result.tool_calls
                        )

                        explained = any(
                            t["name"] == "query_knowledge"
                            and t["result"].get("success") is True
                            and t["arguments"].get("poi_id")
                                == guide_state.current_poi
                            for t in result.tool_calls
                        )

                        if explained:
                            guide_state.guide_phase = "explaining"
                            guide_state.pending_speech_id = str(uuid4())

                        elif arrived:
                            guide_state.guide_phase = "arrived"
                            guide_state.pending_speech_id = str(uuid4())
                            result.reply = (
                                "已经到达目标展品，"
                                "请问需要我为您介绍吗？"
                            )

                    result.state = guide_state.to_dict()

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc)
        ) from exc

    except RuntimeError as exc:

        logger.exception(
            "Agent runtime error"
        )

        raise HTTPException(
            status_code=503,
            detail="Agent service is temporarily unavailable."
        ) from exc

    except Exception as exc:

        logger.exception(
            "Agent execution failed"
        )

        raise HTTPException(
            status_code=502,
            detail="Agent execution failed."
        ) from exc

    # Suppress unconfirmed-arrival announcements in voice mode.
    if guide_voice:
        silent_replies = {
            "本次导航未能确认到达，已暂停后续讲解，请确认机器人状态。",
            "导航状态尚未确认，已暂停后续任务。",
            "尚未确认到达目标展品，已暂停讲解。",
        }

        nav_status = result.state.get(
            "navigation_status", "unknown"
        )

        if (
            result.reply in silent_replies
            and nav_status not in {"blocked", "failed", "cancelled"}
        ):
            logger.info(
                "Navigation announcement suppressed: %s",
                result.reply
            )
            result.reply = ""
            result.speech = []

    return build_agent_response(
        resolved_id,
        result
    )


# ==========================================
# 图片数据处理（新增自动缩放）
# ==========================================

def prepare_image_data_url(
    image_base64: str,
    mime_type: str
) -> str:

    """
    验证 Base64 图片，并根据分辨率自动缩放。

    处理流程：

    1. 验证 MIME 类型
    2. 解码 Base64
    3. 检查文件大小
    4. 检查实际图片格式
    5. 检查图片分辨率
    6. 超过 640 像素时等比例缩小
    7. 转换为 Data URL
    """

    # 验证 MIME 类型
    if mime_type not in ALLOWED_IMAGE_TYPES:

        raise HTTPException(
            status_code=400,
            detail="Unsupported image type."
        )

    # 允许纯 Base64 或完整 Data URL
    image_base64 = image_base64.strip()

    if image_base64.startswith("data:"):

        prefix = f"data:{mime_type};base64,"

        if not image_base64.startswith(prefix):

            raise HTTPException(
                status_code=400,
                detail="Image MIME type mismatch."
            )

        image_base64 = image_base64[len(prefix):]

    # Base64 长度预检查
    max_encoded_length = (
        (MAX_IMAGE_BYTES + 2) // 3
    ) * 4

    if len(image_base64) > max_encoded_length:

        raise HTTPException(
            status_code=413,
            detail="Image exceeds 10 MB limit."
        )

    # Base64 解码
    try:

        image_bytes = base64.b64decode(
            image_base64,
            validate=True
        )

    except (binascii.Error, ValueError) as exc:

        raise HTTPException(
            status_code=400,
            detail="Invalid Base64 image data."
        ) from exc

    if not image_bytes:

        raise HTTPException(
            status_code=400,
            detail="Image is empty."
        )

    if len(image_bytes) > MAX_IMAGE_BYTES:

        raise HTTPException(
            status_code=413,
            detail="Image exceeds 10 MB limit."
        )

    # ======================================
    # 检查图片实际格式
    # ======================================

    is_jpeg = image_bytes.startswith(
        b"\xff\xd8\xff"
    )

    is_png = image_bytes.startswith(
        b"\x89PNG\r\n\x1a\n"
    )

    is_webp = (
        len(image_bytes) >= 12
        and image_bytes[:4] == b"RIFF"
        and image_bytes[8:12] == b"WEBP"
    )

    format_valid = {
        "image/jpeg": is_jpeg,
        "image/png": is_png,
        "image/webp": is_webp,
    }

    if not format_valid[mime_type]:

        raise HTTPException(
            status_code=400,
            detail="Image content does not match MIME type."
        )

    # ======================================
    # 自动图片缩放
    # ======================================

    try:

        with Image.open(io.BytesIO(image_bytes)) as source:

            width, height = source.size

            # 防止图片像素数量过大
            if width * height > MAX_IMAGE_PIXELS:

                raise HTTPException(
                    status_code=413,
                    detail="Image pixel count exceeds safety limit."
                )

            # 确认图片可以正常解码
            source.load()

            # 小图片直接返回，不重复压缩
            if max(width, height) <= MAX_IMAGE_SIDE:

                return (
                    f"data:{mime_type};base64,"
                    f"{image_base64}"
                )

            # 处理 EXIF 方向
            image = ImageOps.exif_transpose(source)

            # 等比例缩放
            image.thumbnail(
                (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE),
                Image.Resampling.LANCZOS
            )

            # ==================================
            # 转换为 RGB
            # ==================================

            if image.mode != "RGB":

                image = image.convert("RGBA")

                background = Image.new(
                    "RGBA",
                    image.size,
                    "white"
                )

                background.alpha_composite(image)

                image = background.convert("RGB")

            # ==================================
            # 转换为 JPEG
            # ==================================

            buffer = io.BytesIO()

            image.save(
                buffer,
                format="JPEG",
                quality=85,
                optimize=True
            )

            resized_bytes = buffer.getvalue()

            resized_base64 = base64.b64encode(
                resized_bytes
            ).decode("ascii")

            logger.info(
                "Vision image resized: %dx%d -> %dx%d",
                width,
                height,
                image.width,
                image.height
            )

            return (
                "data:image/jpeg;base64,"
                f"{resized_base64}"
            )

    except HTTPException:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError
    ) as exc:

        raise HTTPException(
            status_code=400,
            detail="Image cannot be decoded."
        ) from exc


# ==========================================
# 服务状态
# ==========================================

@app.get("/")
def root():

    return {
        "service": "AgentOS Guide Agent",
        "version": API_VERSION,
        "status": "running",
        "capabilities": [
            "text",
            "voice",
            "vision",
            "tools",
            "sessions"
        ]
    }


# ==========================================
# 文本对话接口
# ==========================================

@app.post(
    "/v1/chat",
    response_model=AgentResponse
)
def v1_chat(
    request: ChatRequest
):

    return run_agent(
        message=request.message,
        session_id=request.session_id
    )


# ==========================================
# 语音识别文本接口
# ==========================================

@app.post(
    "/v1/voice/transcripts",
    response_model=AgentResponse
)
def voice_transcript(
    request: VoiceTranscriptRequest
):

    """
    接收 ASR 模块输出的文字。

    返回：
        reply
        speech
        tool_calls
        state
    """

    # Deterministic voice cancellation.
    import re

    normalized = re.sub(
        r"[\s，。！？、,.!?]+",
        "",
        request.transcript
    ).lower()

    stop_commands = {
        "停止",
        "停下",
        "停下来",
        "停止导航",
        "取消导航",
        "取消任务",
        "不要走了",
        "别走了",
        "请停止导航",
        "请停下",
        "stop",
        "stopnavigation"
    }

    if normalized in stop_commands:
        resolved_id, session = sessions.get_or_create(
            request.session_id
        )

        stopped = stop_navigation()

        # Do not wait for the occupied session lock.
        # Return a conservative state snapshot.
        state = session.agent.state.to_dict()
        state.update({
            "navigation_status": stopped["status"],
            "navigation_task_id": None if stopped["success"]
                else state.get("navigation_task_id"),
            "stop_confirmed": stopped["success"],
            "can_start": (
                stopped["result"].get("can_start")
                if stopped["success"] else None
            )
        })

        return AgentResponse(
            session_id=resolved_id,
            reply=stopped["reply"],
            speech=[],
            tool_calls=[{
                "name": "cancel_navigation",
                "arguments": {},
                "result": stopped["result"]
            }],
            state=state
        )

    # Explicit high-priority navigation switching.
    switch_match = re.fullmatch(
        r"(?:请)?(?:改去|换去|改为去|改成去|换成去|直接改去)"
        r"(?:第)?([一二12])号展品"
        r"(到达后介绍一下|并介绍一下|然后介绍一下)?",
        normalized
    )

    if switch_match:

        resolved_id, session = sessions.get_or_create(
            request.session_id
        )

        # Enable this experimental route only for simulation.
        if (
            os.getenv("ROBOT_BACKEND") != "navigation"
            or os.getenv("NAVIGATION_BASE_URL", "").rstrip("/")
                != "http://127.0.0.1:19090"
        ):
            return AgentResponse(
                session_id=resolved_id,
                reply="自动目标切换尚未通过真机验收。",
                speech=[],
                tool_calls=[],
                state=session.agent.state.to_dict()
            )

        if not NAVIGATION_SWITCH_LOCK.acquire(blocking=False):
            return AgentResponse(
                session_id=resolved_id,
                reply="已有目标切换任务正在处理。",
                speech=[],
                tool_calls=[],
                state=session.agent.state.to_dict()
            )

        try:
            with NAVIGATION_COMMAND_LOCK:

                stopped = stop_navigation()
                epoch = NAVIGATION_REQUEST_EPOCH

                if (
                    not stopped["success"]
                    or stopped["result"].get("can_start") is not True
                ):
                    return AgentResponse(
                        session_id=resolved_id,
                        reply="尚未确认机器人可以重新出发，已禁止目标切换。",
                        speech=[],
                        tool_calls=[{
                            "name": "cancel_navigation",
                            "arguments": {},
                            "result": stopped["result"]
                        }],
                        state=session.agent.state.to_dict()
                    )

            number = switch_match.group(1)
            target = "一" if number in {"一", "1"} else "二"

            message = f"带我去{target}号展品"

            if switch_match.group(2):
                message += "，到达后介绍一下。"
            else:
                message += "，到达后询问我是否需要介绍。"

            response = run_agent(
                message=message,
                session_id=resolved_id,
                switch_epoch=epoch,
                guide_voice=True
            )

            response.tool_calls.insert(0, {
                "name": "cancel_navigation",
                "arguments": {},
                "result": stopped["result"]
            })

            return response

        finally:
            NAVIGATION_SWITCH_LOCK.release()

    return run_agent(
        message=request.transcript,
        session_id=request.session_id,
        guide_voice=True
    )


# ==========================================
# 视觉理解接口
# ==========================================

@app.post(
    "/v1/vision/analyze",
    response_model=AgentResponse
)
def vision_analyze(
    request: VisionRequest
):

    """
    接收视觉模块上传的图片。

    处理流程：

    1. 验证图片
    2. 自动缩放图片
    3. 转换为 Data URL
    4. 交给 Agent
    5. 调用 Qwen3-Omni
    6. 返回识别结果和工具调用信息
    """

    image_url = prepare_image_data_url(
        image_base64=request.image_base64,
        mime_type=request.mime_type
    )

    return run_agent(
        message=request.message,
        session_id=request.session_id,
        image_url=image_url
    )


# ==========================================
# 获取会话状态
# ==========================================

@app.get(
    "/v1/sessions/{session_id}/state"
)
def session_state(
    session_id: str
):

    session = sessions.get(
        session_id
    )

    if session is None:

        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    with session.lock:

        return session.agent.state.to_dict()


# ==========================================
# 删除会话
# ==========================================

@app.delete(
    "/v1/sessions/{session_id}",
    status_code=204
)
def delete_session(
    session_id: str
):

    if not sessions.delete(
        session_id
    ):

        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    return Response(
        status_code=204
    )


# ==========================================
# 兼容旧版接口
# ==========================================

LEGACY_SESSION_ID = "legacy-default"


@app.get("/state")
def get_state():

    _, session = sessions.get_or_create(
        LEGACY_SESSION_ID
    )

    with session.lock:

        return session.agent.state.to_dict()


@app.post("/chat")
def chat(
    request: ChatRequest
):

    response = run_agent(
        request.message,
        LEGACY_SESSION_ID
    )

    return {
        "reply": response.reply,
        "state": response.state
    }

# Independent navigation cancellation API

@app.post("/v1/navigation/stop")
def stop_navigation():
    global NAVIGATION_REQUEST_EPOCH

    with NAVIGATION_COMMAND_LOCK:
        NAVIGATION_REQUEST_EPOCH += 1
        with sessions._lock:
            active_sessions = list(sessions._sessions.values())

            for session in active_sessions:
                session.agent.navigation_cancel_event.set()

        try:
            result = execute_tool("cancel_navigation", {})
        except Exception:
            logger.exception("Navigation stop failed")
            result = {
                "success": False,
                "status": "unknown",
                "stop_confirmed": False,
                "can_start": None
            }

        for session in active_sessions:
            session.agent.navigation_stop_result = dict(result)

            session.agent.state.update_navigation(
                "cancel_navigation",
                result,
                {}
            )

    confirmed = (
        result.get("success") is True
        and result.get("status") == "stopped"
        and result.get("stop_confirmed") is True
    )

    return {
        "success": confirmed,
        "status": "stopped" if confirmed else "unknown",
        "result": result,
        "reply": (
            "机器人已确认停止导航。"
            if confirmed else
            "停止指令已处理，但尚未确认机器人停止。"
        )
    }


# AGENTOS_API_KEY_MIDDLEWARE
import os
import secrets
from fastapi import Request
from fastapi.responses import JSONResponse


@app.middleware("http")
async def api_key_authentication(request: Request, call_next):

    expected_key = os.getenv("AGENTOS_API_KEY", "")

    if not expected_key:
        if os.getenv("AGENTOS_REQUIRE_AUTH", "false").lower() == "true":
            return JSONResponse(
                status_code=503,
                content={"detail": "API authentication not configured"}
            )

        return await call_next(request)

    provided_key = request.headers.get("X-API-Key", "")

    if not secrets.compare_digest(
        provided_key.encode("utf-8"),
        expected_key.encode("utf-8")
    ):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing API key"}
        )

    return await call_next(request)


# GUIDE_EVENT_API_V1

class GuideEventRequest(BaseModel):
    session_id: str = Field(
        min_length=1,
        max_length=128
    )

    event_id: str = Field(
        min_length=1,
        max_length=128
    )

    event_type: Literal[
        "visitor_detected",
        "speech_finished"
    ]

    speech_id: str | None = Field(
        default=None,
        max_length=128
    )


@app.post("/v1/guide/events")
def guide_event(request: GuideEventRequest):

    resolved_id, session = sessions.get_or_create(
        request.session_id
    )

    if not session.lock.acquire(blocking=False):
        raise HTTPException(
            status_code=409,
            detail="Guide session is busy"
        )

    try:
        with NAVIGATION_COMMAND_LOCK:

            state = session.agent.state

            def respond(accepted, reply="", reason=None):
                return {
                    "session_id": resolved_id,
                    "accepted": accepted,
                    "reason": reason,
                    "reply": reply,
                    "speech": [],
                    "tool_calls": [],
                    "state": state.to_dict()
                }

            if request.event_id in session.guide_event_ids:
                return respond(False, reason="duplicate_event")

            if request.event_type == "visitor_detected":

                if (
                    NAVIGATION_SWITCH_LOCK.locked()
                    or state.get_guide_state() != "idle"
                ):
                    return respond(
                        False,
                        reason="guide_not_idle"
                    )

                state.guide_phase = "greeting"
                state.pending_speech_id = str(uuid4())

                reply = (
                    "您好，欢迎参观！"
                    "请问您想了解哪个展品？"
                )

            elif request.event_type == "speech_finished":

                if (
                    not request.speech_id
                    or request.speech_id
                        != state.pending_speech_id
                ):
                    return respond(
                        False,
                        reason="speech_id_mismatch"
                    )

                if state.guide_phase in {
                    "greeting", "explaining"
                }:
                    state.guide_phase = "waiting"

                state.pending_speech_id = None
                reply = ""

            else:
                return respond(
                    False,
                    reason="unsupported_event"
                )

            if len(session.guide_event_ids) >= 1024:
                session.guide_event_ids.clear()

            session.guide_event_ids.add(
                request.event_id
            )

            return respond(True, reply)

    finally:
        session.lock.release()
