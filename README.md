# AgentOS Guide Agent

**v1.0.0-rc.1 · Integration Release Candidate**

基于 **Qwen3-Omni + NVIDIA DGX Spark** 的多模态展厅导览 Agent 框架，提供意图理解、工具调用、任务调度、会话管理与机器人模块接入能力。

> 当前版本已完成模拟环境测试以及真实机器人语音、导航和展品讲解的阶段性端到端联调。摄像头端到端集成、导航状态同步稳定性及长期可靠性仍需进一步验证。本项目不是生产级安全控制系统。

## 核心功能

- 本地多模态推理：文本、ASR 转写文本、单张图片理解。
- 会话管理：短期记忆、独立会话状态及清理。
- 自主导览：访客检测、迎宾、导航、到达确认、展品讲解与播报完成事件。
- 任务调度：导航轮询、用户停止指令、模拟环境高优先级目标切换。
- 故障保护：导航受阻、定位不可用、通信异常及停止未确认时暂停后续任务。
- 工程交付：FastAPI、API Key 鉴权、Python 客户端、一键启停与健康检查。

## 系统架构

```mermaid
flowchart TD
    A["ASR / Camera / Visitor events"] --> B["AgentOS HTTP API"]
    B --> C["Session + Guide State"]
    C --> D["LLM Agent + Task Manager"]
    D <--> E["Qwen3-Omni / vLLM"]
    D --> F["Tool execution"]
    F --> G["Exhibit knowledge"]
    F --> H["Navigation adapter"]
    H --> I["Mock navigation / Real navigation service"]
    B --> J["Reply + state + tool results"]
    J --> K["External TTS"]
```

模型采用内部 JSON 动作决策与 Python 工具执行，不依赖 vLLM 原生自动工具调用解析器。真实语音播放、定位和运动控制由外部模块负责。

## 项目结构

```text
agent/
  llm_agent.py       # 模型决策、工具执行
  state.py           # 会话和导览状态
  task_manager.py    # 导航监控
  prompt.py
  toolkit.py
robot/
  navigation_robot.py
tools/
config/poi_mapping.json
mocks/navigation_server.py
client/agentos_client.py
examples/integration_demo.py
scripts/
docs/INTEGRATION.md
api_server.py
CHANGELOG.md
```

## 快速开始（已有 Spark 部署）

需要 Python 虚拟环境、项目依赖、已有 Qwen3-Omni 容器 `agentos-omni-thinker` 及本地模型挂载。启动脚本不负责从零创建模型容器。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

首次部署需在本机生成或配置 `.agentos_api_key`（不要提交 Git），并将 `AGENTOS_HOST` 设置为实际监听地址。已有部署可沿用原有配置。

```bash
./scripts/start_campus.sh mock
# 另一个终端
./scripts/check_services.sh mock
# 确认无人使用该模拟环境后关闭
./scripts/stop_all.sh
```

真实导航接入使用 `./scripts/start_campus.sh real`，默认禁止运动；真实运动授权和停机必须由现场负责人完成。

## Python 客户端

```bash
pip install httpx
```

在运行环境中设置 `AGENTOS_BASE_URL` 和 `AGENTOS_API_KEY`，不要把真实密钥写入代码。

```python
from client import AgentOSClient

with AgentOSClient(session_id="visitor-001") as agent:
    print(agent.health())
    print(agent.chat("请介绍你的导览功能。")["reply"])
```

同一访客的语音和视觉模块应共享会话 ID；TTS 实际完成后使用返回的播报 ID 通知服务。导航停止为全局操作，不能视为独立会话操作。

完整请求格式、导航协议和客户端方法见 [模块接入指南](docs/INTEGRATION.md)。

## API 概览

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

受控部署使用 `X-API-Key` 鉴权。HTTP 200 不等于业务成功；应检查状态和工具结果。

## 测试记录（2026-12-06，Spark 模拟环境）

| 场景 | 已观察结果 |
|---|---|
| 连续文本请求 | 20/20 成功，平均 1.12 s |
| 五个独立会话并发 | 5/5 成功，平均 6.396 s |
| 单图视觉回归 | 2 次成功，平均 2.297 s |
| 导航故障回归 | 6 组场景、21 项检查通过 |
| 客户端模拟导览 | 导航与讲解 12.616 s（包含 8 s 模拟运动） |
| 部署 | 一键关闭、冷启动、健康检查及重启后业务恢复通过 |

这些数据是开发环境有限样本，不是通用性能基准。并发测试仅覆盖独立文本会话，真实运动并发、长期运行及复杂图像准确率未验收。

## 真机联调记录（2026-12-10）

在 NVIDIA DGX Spark 与真实机器人环境下，完成了以下阶段性验证：

| 场景 | 验证结果 |
|---|---|
| 真实语音指令接入 | 已验证 |
| AgentOS 意图理解与工具调用 | 已验证 |
| 真实机器人点位导航 | 已验证 |
| 展品知识查询与语音讲解 | 已验证 |
| 语音、导航与讲解端到端流程 | 已跑通 |
| 跨网络 SSH 通信 | 已验证 |
| 单图视觉理解接口 | 已独立验证 |
| 摄像头端到端集成 | 待进一步验证 |
| 连续导览状态同步 | 存在延迟问题 |

端到端导览流程：

用户语音 → ASR 转写 → AgentOS → 导航工具 →
到达确认 → 知识查询 → TTS 播报

AgentOS 负责意图理解、任务编排、状态管理及外部模块接入。
底层语音识别、语音合成、机器人定位与运动控制由外部模块提供。

## 默认服务端口

| 服务 | 默认端口 |
|---|---:|
| Qwen3-Omni | 8002 |
| AgentOS HTTP API | 8073 |
| Mock Navigation | 19090 |
| Real Navigation SSH endpoint | 18091 |

实际部署地址可通过环境变量配置。
Mock 与真实导航的运行环境应保持隔离。

## 已知问题

- 连续真机导览过程中，曾出现导航状态确认及讲解播报延迟。
- 语音模式下减少重复的未确认到达提示，该调整不代表导航状态同步问题已解决。
- 长时间运行与复杂现场场景尚未完成充分验证。
- 真实机器人仍需独立的安全控制与急停机制。

## 安全与限制

- 模型端口仅供内部调用；管理员需配置并验证 Docker 防火墙及持久化。
- 当前 HTTP 仅用于受控联调，正式部署应提供加密通信、访问隔离及权限控制。
- 会话状态保存在进程内存，重启后丢失。
- 目标切换和故障保护的测试不能替代真实机器人独立急停与安全控制。
- 公开仓库中的部署默认值仅为历史开发环境配置，正式接入地址由负责人私下提供。

## 版本记录

见 [CHANGELOG.md](CHANGELOG.md)。当前为 1.0 发布候选版，已完成阶段性真机联调，待稳定性及剩余模块验收后再发布正式版。
