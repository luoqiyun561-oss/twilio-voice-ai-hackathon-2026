# Character Brain — 角色与交互大脑

> 负责人：**队友 A — [@luoqiyun561-oss](https://github.com/luoqiyun561-oss)**
> 状态：**占位角色 MVP 已实现**；真实角色与剧情待写，Gemini 路径需配置 API Key 后实测。

这是独立的 Python FastAPI 服务，实现 [contracts/v1.1](../contracts/README.md) 的五个动作。它不依赖 Twilio；Voice Runtime 通过 HTTP 调用它。

## 已实现

- `POST /v1.1/calls/start` — 开场白，`turn_id=0`，NDJSON 流
- `POST /v1.1/calls/reply` — 接收 `user_text`，流式 `reply_start` → `text_delta` → `reply_end`
- `POST /v1.1/calls/interrupt` — 按实际播出的 `spoken_text` 截断/补齐助手记忆，支持开场 `turn_id=0`
- `POST /v1.1/calls/end` — 保存记忆并结束
- `POST /v1.1/callers/reset` — 清除来电者档案，重开新档
- `GET /health` — 健康检查
- SQLite 跨通话记忆：按 `caller_key` 保存；`caller_key=null` 时只保留本次通话内存
- `reply_start`/`text_delta` 的供应商无关 `delivery`（固定枚举）
- 请求重放、错误格式、Bearer Token 鉴权（设置 `BRAIN_INTERNAL_TOKEN` 时启用）
- 两个后端：
  - `placeholder`：确定性本地后端，不调用 LLM，用于联调和测试
  - `gemini`：Google Gemini 文本流式生成（需要 `GEMINI_API_KEY`）

## 快速开始（PowerShell）

```powershell
cd D:\Agent\Projects\twilio-voice-ai-hackathon-2026\brain
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m npc_brain
```

默认监听 `http://127.0.0.1:8780`，使用 `placeholder` 后端和 `brain\data\brain.sqlite3`。另开终端：

```powershell
Invoke-RestMethod http://127.0.0.1:8780/health
```

运行测试：

```powershell
cd D:\Agent\Projects\twilio-voice-ai-hackathon-2026\brain
.\.venv\Scripts\python.exe -m pytest
```

## 切换到 Gemini

在 `brain\.env` 里配置（不要把真实 Key 提交到 Git）：

```dotenv
BRAIN_LLM_PROVIDER=gemini
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
BRAIN_PERSONA_PATH=persona/placeholder.md
```

然后重新启动 `python -m npc_brain`。`persona/placeholder.md` 当前只是技术占位人设；最终英文角色、悬疑/营救剧情、语气和边界由后续剧本替换。

## 当前限制

- `placeholder` 后端只会确定性回声和提示，不是最终体验。
- Gemini 后端目前只流式生成**文本**；`delivery` 与 `end_call` 还是简单规则，尚未让模型/剧情状态决定情绪和结束时机。
- 尚未进行 Gemini 真实 API 调用测试（本机没有配置 Key）；已用假客户端单测流式适配器。
- Twilio 注册受阻，Voice Runtime 的真实拨测待后续处理。
- 契约仍是 `v1.1-draft`；本分支修正了“开场白被打断时 `turn_id` 必须允许 0”的契约问题。

## 目录

| 路径 | 用途 |
| --- | --- |
| `src/npc_brain/app.py` | FastAPI 路由、鉴权、错误处理、NDJSON 响应 |
| `src/npc_brain/service.py` | 会话状态、流式事件、打断修正、跨通话记忆 |
| `src/npc_brain/backends.py` | Placeholder / Gemini 后端与 delivery 规则 |
| `src/npc_brain/store.py` | SQLite 来电者档案 |
| `src/npc_brain/models.py` | Pydantic 请求与错误模型 |
| `persona/placeholder.md` | 技术占位人设（最终需替换） |
| `tests/` | 契约、流、记忆、打断、重放、鉴权测试 |
| `evals/` | 后续角色评测集 |
| `artifacts/` | 后续测试报告和交付证据 |
