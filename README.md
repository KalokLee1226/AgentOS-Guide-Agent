# AgentOS Guide Agent

基于 **Qwen3-Omni + NVIDIA DGX Spark** 的多模态展厅导览 Agent 原型。项目负责理解访客的文字和图片请求，规划导航、展品知识查询与语音播报动作，并通过 HTTP API 与视觉、语音及机器人模块对接。

> 当前为研究与演示原型。导航和播报使用 `MockRobot`，**不代表真实机器人已移动或播放声音**；真实机器人 SDK、ROS2/Isaac Sim 联调尚未完成。

## 1. 已实现与验证

| 能力 | 当前状态 |
| --- | --- |
| Qwen3-Omni 本地文本推理 | ✅ 已验证 |
| 图片输入与图像描述 | ✅ 单图端到端测试通过 |
| JSON 工具决策与执行 | ✅ 已验证基本流程 |
| `navigate_to` 模拟导航 | ✅ 已验证 |
| `query_knowledge` 展品知识查询 | ✅ 已验证 |
| `speak` 模拟播报 | ✅ 已验证 |
| 会话 ID、短期记忆、AgentState | ✅ 基本测试通过 |
| FastAPI 文本、语音转写、视觉接口 | ✅ 已验证 |
| 真实机器人控制、实际 TTS 播放 | ⏳ 未完成 |
| 并发压力测试、长期可靠性评测 | ⏳ 未完成 |

当前版本采用 **AgentOS 内部 JSON 决策机制**：模型每轮输出一个 JSON 动作，由 Python 解析、校验动作名称与参数并执行。**不依赖 vLLM 原生 `tool_choice="auto"`**，因为当前 Qwen3-Omni 服务未启用相应解析器。此机制尚不能保证所有输入下都能产生合法 JSON，仍需持续评测。

## 2. 架构

```text
文本请求 ──────────────┐
ASR 转写文本 ─────────┤
图片（Base64）─────────┤
                     ▼
              FastAPI (8000)
                     │ session_id
                     ▼
              LLMAgent + AgentState
                     │ OpenAI-compatible API
                     ▼
            Qwen3-Omni / vLLM (8002)
                     │ JSON: final / tool action
                     ▼
               Agent 工具执行层
                ├── navigate_to → RobotAdapter → MockRobot
                ├── query_knowledge → 本地展品知识
                └── speak → 语音工具 / MockRobot
                     │
                     ▼
       reply / speech / tool_calls / state
```

职责分工：视觉模块采集和编码图片，AgentOS 调用 Omni 理解；语音模块将 ASR 文本传入 AgentOS，并可将 `reply` 送给外部 TTS；机器人控制通过 RobotAdapter 对接。普通文本或图片提问默认不触发 `speak`，明确请求语音播报时才允许该工具。

## 3. 项目结构

```text
agentos_demo/
├── agent/
│   ├── llm_agent.py       # Omni 调用、JSON 决策、会话记忆
│   ├── prompt.py          # 导览行为及 JSON 输出约束
│   ├── state.py           # current_poi / visited_pois / status
│   ├── toolkit.py         # 工具定义与执行分发
│   └── rule_agent.py
├── robot/
│   ├── base.py           # RobotAdapter 抽象
│   ├── factory.py        # 后端选择
│   └── mock_robot.py     # 模拟机器人
├── tools/
│   ├── navigation.py
│   ├── knowledge.py
│   └── speech.py
├── tests/
├── examples/
├── api_server.py         # HTTP API
├── main.py               # 命令行入口
├── requirements.txt
├── .env.example
└── README.md
```

## 4. 已验证的 DGX Spark 环境

| 配置 | 值 |
| --- | --- |
| 硬件 | NVIDIA DGX Spark / GB10 / ARM64 |
| 推理容器 | `vllm/vllm-omni:v0.3.2.0` |
| 容器中的 vLLM | `0.32.0` |
| 容器名称 | `agentos-omni-thinker` |
| Served model ID | `/models/Qwen3-Omni` |
| vLLM API | `http://127.0.0.1:8002/v1` |
| AgentOS API | `http://127.0.0.1:8000` |
| 模型上下文上限 | `2048` tokens（当前配置） |
| Robot backend | `mock` |

当前容器已使用 `--omni`、`--deploy-config /config/thinker.yaml` 等参数部署成功。**已有容器不要重复 `docker run`**；若需要重建容器，应先完整保存模型挂载、部署配置和启动参数。共享 Spark 上不要擅自停止其他项目服务。

## 5. 环境配置

在项目目录中创建 Python 虚拟环境并安装依赖：

```bash
cd /home/nvidia/projects/agentos_demo
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

创建本机 `.env`（**不要提交到 GitHub**）：

```dotenv
LLM_BASE_URL=http://127.0.0.1:8002/v1
LLM_API_KEY=local
LLM_MODEL=/models/Qwen3-Omni
ROBOT_BACKEND=mock
```

`local` 是本地无鉴权模型接口使用的占位 Key，不代表已配置 API 鉴权。若以后切换到云端服务，应设置相应地址、模型及真实密钥，并确保 Agent 使用的 JSON 输出协议与目标模型兼容。

## 6. 日常启动与停止

### 6.1 检查 / 启动已有 Omni 容器

```bash
docker ps -a --filter name=agentos-omni-thinker

# 只有在容器停止时才执行：
docker start agentos-omni-thinker

# 检查模型是否就绪：
curl -f http://127.0.0.1:8002/v1/models
```

容器显示 `Up` 不一定意味着模型加载完成；可检查：

```bash
docker logs --tail 50 agentos-omni-thinker
```

### 6.2 启动 AgentOS API

```bash
cd /home/nvidia/projects/agentos_demo
source .venv/bin/activate
python -m uvicorn api_server:app --host 127.0.0.1 --port 8000
```

另开一个终端检查：

```bash
curl http://127.0.0.1:8000/
```

交互式 API 文档（在 Spark 本机打开）：`http://127.0.0.1:8000/docs`。

### 6.3 停止

- AgentOS API 前台终端按 `Ctrl+C`，仅停止 API。
- SSH 或 VS Code 断开通常不会停止后台 Docker 容器。
- 仅在确认无人使用该共享模型服务时，才执行 `docker stop agentos-omni-thinker`。
- 重新运行 API 前先确认 `8000` 端口没有旧进程；修改 Python 源码后需重启未启用热重载的 API。

## 7. HTTP API

所有示例均为 Spark **本机访问**。接口响应统一包含：

```json
{
  "session_id": "会话标识",
  "reply": "面向访客的文字回答",
  "speech": [],
  "tool_calls": [],
  "state": {
    "current_poi": null,
    "visited_pois": [],
    "status": "idle"
  }
}
```

`speech` 是工具返回的播报文本列表，**不等于真实音频**；`tool_calls` 记录执行动作及结果。相同 `session_id` 用于延续上下文，不传则创建新会话。会话数据目前只存于 API 进程内存，重启即丢失。

### 7.1 文本对话 `POST /v1/chat`

```bash
curl -sS --max-time 180 -X POST http://127.0.0.1:8000/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"请介绍一下1号展品。"}'
```

可选字段：`session_id`、`source`（`text` / `voice` / `robot` / `other`）。现阶段 `source` 作为来源标记接收，并不改变工具权限策略。

### 7.2 ASR 文本 `POST /v1/voice/transcripts`

```bash
curl -sS --max-time 180 -X POST http://127.0.0.1:8000/v1/voice/transcripts \
  -H 'Content-Type: application/json' \
  -d '{"transcript":"请介绍一下1号展品。"}'
```

语音组读取响应中的 `reply` 并交给其 TTS 服务即可。`speak` 是机器人播报工具，由明确播报指令触发；请勿假定所有请求都会产生 `speech`。

### 7.3 视觉分析 `POST /v1/vision/analyze`

请求字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `message` | string | 问题，默认“请描述这张图片。” |
| `image_base64` | string | 图片 Base64，或完整 Data URL |
| `mime_type` | string | `image/jpeg`、`image/png`、`image/webp` |
| `session_id` | string / null | 可选，会话延续 |

当前单张图片限制为 **10 MB**（原始解码后大小）。服务会检查 Base64 格式和基本图片文件头。

示例（需在当前 Python 环境安装 `requests`）：

```python
import base64
import requests

with open("/home/nvidia/test_small.jpg", "rb") as f:
    encoded = base64.b64encode(f.read()).decode("utf-8")

response = requests.post(
    "http://127.0.0.1:8000/v1/vision/analyze",
    json={
        "message": "请描述这张图片中的主要内容。",
        "image_base64": encoded,
        "mime_type": "image/jpeg",
    },
    timeout=180,
)
response.raise_for_status()
print(response.json()["reply"])
```

视觉组负责提供真实图片；AgentOS 负责将图片和文字发给 Omni。默认只返回文字，不主动导航或播报。图片数据在当前请求结束后从对话历史移除，后续追问可能需要重新提供图片。

### 7.4 会话状态及删除

```text
GET    /v1/sessions/{session_id}/state
DELETE /v1/sessions/{session_id}
```

另保留兼容接口 `GET /state` 与 `POST /chat`。后续集成优先使用 `/v1/*`。

## 8. 已完成的端到端测试（2026-11-13）

| 场景 | 观察到的结果 |
| --- | --- |
| “你好，请介绍一下你自己。” | 返回完整 `reply`，`speech=[]`、`tool_calls=[]` |
| “请带我去1号展品。” | `navigate_to(exhibit_1)` 成功；更新 `current_poi` 和 `visited_pois`；随后查询知识 |
| “请介绍一下1号展品。” | `query_knowledge(exhibit_1)` 成功，无不必要播报 |
| “请语音播报一下1号展品的介绍。” | `query_knowledge → speak → final` |
| 同会话追问“那这个展品主要涉及哪些技术？” | 正确关联前一轮的1号展品 |
| 上传测试图片 | HTTP 200；返回具体图像描述；`speech=[]`、`tool_calls=[]` |

上述是少量功能性验证，不代表模型识别准确率、工具调用成功率或安全性已完成系统评测。

## 9. 联调与端口安全

- `8002`：Omni 推理接口，供 AgentOS 调用。当前 Docker 端口映射曾显示 `0.0.0.0:8002`，**可能在可达网络上对外监听**；应由管理员核查防火墙和访问控制，避免未鉴权推理接口暴露。
- `8000`：AgentOS API。当前绑定 `127.0.0.1`，仅本机可访问。
- SSH Remote-SSH 或端口转发可供开发调试；VS Code 自动端口转发不等于已经向其他设备开放服务。
- 正式供视觉组、语音组访问前，应配置受控网络入口、鉴权、请求体大小限制、超时及访问日志。不要把无认证 API 直接暴露到公网。
- 机器人控制仍为 `ROBOT_BACKEND=mock`；切换真实后端前必须完成安全测试和权限控制。

## 10. 常见问题

| 现象 | 排查建议 |
| --- | --- |
| `curl: (7) Failed to connect` | 检查地址、端口、`docker ps` 和 API 是否已启动 |
| `400 "auto" tool choice requires ...` | 当前 AgentOS 应使用 JSON 决策版 `llm_agent.py`，不向 Omni 发送 `tool_choice="auto"` |
| `502 Agent execution failed` | 查看 Uvicorn 运行终端的 Traceback，以及 Omni 容器日志 |
| JSON 动作格式错误 | 检查模型返回内容、上下文长度与系统 Prompt；代码会尝试重新要求 JSON |
| 图片报 `400` / `413` | 检查 Base64、MIME 类型、文件内容及 10 MB 限制 |
| 模型上下文超限 | 当前最大 2048 tokens；减少历史消息、图片复杂度和提示词长度 |
| 修改代码没有生效 | 重启 AgentOS API，而非重复创建 Omni 容器 |
| 查询后 `current_poi=null` | 仅知识查询不会移动机器人；且新 `session_id` 对应独立状态 |
| `ModuleNotFoundError: requests` | `requests` 只用于上述 Python 测试脚本，可安装到项目虚拟环境 |

## 11. 后续计划

1. 视觉组与语音组跨设备接口联调，明确会话 ID 和 TTS 消费约定。
2. 多轮长对话、无效 JSON、失败工具、并发请求和长时间运行评测。
3. 完善展品 ID 校验、鉴权、访问审计与会话持久化。
4. RobotAdapter 接入真实机器人 SDK / ROS2，并进行仿真与安全验证。
5. 记录推理延迟、端到端响应时间、显存/统一内存及工具调用成功率。

---

**用途说明：** 本仓库用于研究与原型演示。Mock 工具返回成功不等于真实硬件动作或语音播放成功；所有真实机器人动作应经过独立的控制和安全验证。
