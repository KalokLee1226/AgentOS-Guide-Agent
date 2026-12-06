# AgentOS 模块统一接入指南

版本：V1.0
服务版本：1.0.0-rc.1

## 1. 系统简介

AgentOS 部署于 DGX Spark，使用本地 Qwen3-Omni
多模态大模型，实现意图理解、工具调用、任务调度、
会话管理、自主导览和异常处理。

语音视觉模块与导航模块通过标准 HTTP API 接入，
无需直接调用大模型或修改 AgentOS 核心代码。

## 2. 服务配置

- 校园网入口：http://agentos-host.example:8073
- Spark 内部入口：http://spark-host.example:8000
- 数据格式：JSON
- 字符编码：UTF-8
- 鉴权方式：X-API-Key
- 建议请求超时：180 秒

上述地址仅为示例，实际服务地址及 API Key 由负责人私下提供。
接入设备需要提前加入 IP 白名单。
当前 HTTP 接口仅用于受控联调环境。

## 3. Python 客户端

安装依赖：

    pip install httpx

将仓库中的 client 目录放入业务项目。

初始化：

    from client import AgentOSClient

    agent = AgentOSClient(
        base_url="http://agentos-host.example:8073",
        session_id="visitor-001"
    )

API Key 通过 AGENTOS_API_KEY 环境变量提供，
不要将真实密钥写入代码或提交至仓库。

客户端方法：

| 方法 | 功能 |
|---|---|
| health() | 服务检查 |
| chat(message) | 文本交互 |
| voice(transcript) | 语音转写接入 |
| vision(image_path) | 图片理解 |
| vision_bytes(image_bytes, mime_type, message) | 图像字节接入 |
| visitor_detected(event_id=None) | 访客检测 |
| speech_finished(speech_id, event_id=None) | 播报完成 |
| state() | 会话状态 |
| stop() | 全局导航停止 |
| reset_session() | 清理并重建会话 |
| close() | 关闭客户端连接 |

## 4. 语音模块

ASR 将用户语音转换为文本后：

    result = agent.voice("带我去二号展品，到达后介绍一下。")
    reply = result["reply"]

TTS 模块负责实际播报 reply。

播报完成后，如果存在 pending_speech_id：

    speech_id = result["state"]["pending_speech_id"]
    agent.speech_finished(speech_id)

必须在实际播报完成后发送事件。

语音打断指令示例：

- 停止导航。
- 停下。
- 改去一号展品，到达后介绍一下。

语音模块需要支持播报过程中的用户指令接收，
并负责取消旧的 TTS 播报。

高优先级目标切换目前仅完成模拟环境验收。

## 5. 视觉模块

单张图片理解：

    result = agent.vision(
        "camera.jpg",
        "请描述当前画面。"
    )

摄像头图片字节：

    result = agent.vision_bytes(
        image_bytes,
        mime_type="image/jpeg",
        message="请描述当前画面。"
    )

支持 JPEG、PNG、WebP 格式。
客户端限制图片原始大小不超过 10 MiB。

建议通过关键帧或事件触发方式上传图片，
避免持续逐帧调用模型。

检测到访客后：

    result = agent.visitor_detected()

仅当 accepted 为 true 且 reply 非空时，
执行对应迎宾播报。

同一事件重试时应保持相同 event_id。
语音和视觉模块需使用相同访客会话 ID。

## 6. AgentOS HTTP API

| Method | Endpoint |
|---|---|
| GET | / |
| POST | /v1/chat |
| POST | /v1/voice/transcripts |
| POST | /v1/vision/analyze |
| POST | /v1/guide/events |
| GET | /v1/sessions/{session_id}/state |
| DELETE | /v1/sessions/{session_id} |
| POST | /v1/navigation/stop |

请求头：

    Content-Type: application/json
    X-API-Key: <API_KEY>

语音请求：

    {
        "session_id": "visitor-001",
        "transcript": "带我去一号展品"
    }

视觉请求：

    {
        "session_id": "visitor-001",
        "image_base64": "<BASE64>",
        "mime_type": "image/jpeg",
        "message": "请描述图片"
    }

访客事件：

    {
        "session_id": "visitor-001",
        "event_id": "event-001",
        "event_type": "visitor_detected"
    }

播报完成事件：

    {
        "session_id": "visitor-001",
        "event_id": "event-002",
        "event_type": "speech_finished",
        "speech_id": "<pending_speech_id>"
    }

主要业务返回字段：

- session_id：会话编号
- reply：回复文本
- speech：服务端语音工具结果
- tool_calls：工具调用记录
- state：当前业务状态

事件接口额外提供 accepted 和 reason。

错误处理：

- 400：请求内容错误
- 401：鉴权失败
- 409：事件处理冲突或会话繁忙
- 422：参数校验失败

客户端不会自动重试导航请求。
业务是否成功需要结合返回状态判断，
不能仅依据 HTTP 200。

## 7. 导航模块接口

导航模块作为独立 HTTP 服务提供方。

默认真实导航地址：

    http://127.0.0.1:18090

可通过 NAVIGATION_BASE_URL 配置。

### 7.1 下发目标

POST /api/nav/goal

请求：

    {"point_id": "P2"}

成功响应：

    {
        "ok": true,
        "task_id": "nav-task-001",
        "point_id": "P2",
        "status": "navigating",
        "localized": true,
        "can_start": false,
        "stop_confirmed": false
    }

### 7.2 查询状态

GET /api/nav/status

到达响应：

    {
        "ok": true,
        "task_id": "nav-task-001",
        "point_id": "P2",
        "status": "arrived",
        "localized": true,
        "can_start": true,
        "stop_confirmed": true
    }

支持状态：

- waiting_localization
- idle
- navigating
- arrived
- blocked
- failed

同一次任务必须保持 task_id 一致。

### 7.3 停止导航

POST /api/nav/stop

请求：

    {}

确认停止后的响应：

    {
        "ok": true,
        "task_id": null,
        "point_id": null,
        "status": "idle",
        "localized": true,
        "can_start": true,
        "stop_confirmed": true
    }

stop_confirmed 必须反映实际机器人停止状态。
仅收到停止指令不能视为已经停止。

失败响应示例：

    {
        "ok": false,
        "code": "NOT_LOCALIZED",
        "message": "机器人定位不可用"
    }

### 7.4 点位映射

配置文件：config/poi_mapping.json

| AgentOS | Navigation |
|---|---|
| exhibit_1 | P1 |
| exhibit_2 | P2 |
| exhibit_3 | P3 |

正式联调时根据实际展厅点位进行调整。

## 8. 导览状态

| 状态 | 含义 |
|---|---|
| idle | 空闲 |
| greeting | 迎宾 |
| waiting | 等待指令 |
| processing | 处理任务 |
| navigating | 导航中 |
| arrived | 已到达 |
| explaining | 正在进行讲解流程 |
| attention_required | 需要异常处理 |

只有确认到达目标且确认停止后，
才能进入对应的到达后讲解流程。

定位失败、通信异常、导航受阻和停止未确认时，
暂停相关后续任务。

guide_state 表示 AgentOS 业务阶段，
不代表实际 TTS 已经开始或结束。

## 9. 部署命令

以下命令由 AgentOS 负责人在 Spark 执行。

启动模拟环境：

    ./scripts/start_campus.sh mock

健康检查：

    ./scripts/check_services.sh mock

关闭模拟环境：

    ./scripts/stop_all.sh

启动真实对接环境：

    ./scripts/start_campus.sh real

真实环境默认禁止运动。
实际运动必须在现场确认安全条件后授权。
模拟环境关闭脚本不能用于真实环境。

## 10. 联调测试

Spark 模拟环境完整测试：

    .venv/bin/python -m examples.integration_demo

测试图片默认位于 /home/nvidia/test.jpg。

该脚本仅用于 Spark 模拟环境，
执行前确认没有其他人员使用模拟导航服务。

## 11. 当前验收情况

已完成：

- AgentOS 核心工具调用与会话管理
- Qwen3-Omni 本地多模态模型部署
- 自主迎宾、导航与自动讲解
- 模拟导航中断与目标切换
- 导航异常保护与恢复
- 图像理解基础回归测试
- 短时连续请求与多会话并发测试
- API Key 鉴权与校园网访问
- 一键启动、关闭和健康检查
- Python 客户端模拟联调

待现场验收：

- 实际 ASR 与 TTS 联调
- 摄像头与访客检测接入
- 真实导航协议兼容性
- 真实机器人停止与运动安全
- 完整展厅导览演示

模拟测试结果不能替代真实机器人安全验收。

