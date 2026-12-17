# 架构与职责边界

> 状态：骨架草案。具体实现方案由两位负责人补充，但修改边界或契约前需双方确认。

## 系统上下文

```text
┌─────────┐    PSTN     ┌────────────────────┐
│ 来电者  │ ──────────▶ │ Twilio 电话号码    │
└─────────┘             └─────────┬──────────┘
                                  │
                     TwiML / Conversation Relay
              （STT、TTS、打断、轮次管理由 Twilio 负责）
                                  │ WSS 文本事件
                                  ▼
                     ┌────────────────────────┐
                     │ voice-runtime（队友 B） │
                     │ 电话连接 / 音频表演 /   │
                     │ 部署 / 指标 / 日志       │
                     └───────────┬────────────┘
                                 │ POST /v1/reply
                                 │ application/json
                                 ▼
                     ┌────────────────────────┐
                     │ brain（队友 A）         │
                     │ 人设 / 对话 / 记忆 /    │
                     │ 剧情状态 / 工具          │
                     └───────────┬────────────┘
                                 │
                                 ▼
                           LLM / 外部工具
```

## 组件职责

### brain（队友 A）

- 角色人设、世界知识、说话风格、剧情推进和边界。
- 根据 `session_id` 维护/读取该通电话的角色记忆和状态。
- 产出供应商无关的 `reply_text` 与 `delivery` 表演意图。
- 提供独立的文本测试与角色评测，不依赖 Twilio 即可验证。

不负责：Twilio 凭证、电话号码、音频流、WebSocket、TTS Voice ID、云部署。

### voice-runtime（队友 B）

- Twilio 号码配置、TwiML、Conversation Relay 连接与重连。
- 将来电者的识别文本按契约送到 Brain，并将回复交给 Twilio TTS。
- 将 Brain 的抽象 `delivery` 映射到具体 TTS 的语音参数/标签。
- 处理打断、静音、超时、错误兜底、通话生命周期和观测指标。
- 提供 `stub brain` 模式，使真实 Twilio 通话可在 Brain 未完成时独立验收。

不负责：角色 Prompt、剧情脚本、角色记忆内容的决策。

### contracts（共同）

- `POST /v1/reply` 唯一同步接口；版本化 JSON Schema。
- 字段语义、会话编号、轮次编号、超时/重试/错误格式。
- 任何破坏兼容性的字段变化都必须升级到 `/v2`。

## 状态归属

| 状态 | 归属 | 说明 |
| --- | --- | --- |
| Twilio Call SID / WebSocket | voice-runtime | 一次真实通话的连接信息 |
| `session_id` / `turn_id` | 双方约定 | voice-runtime 创建并随每次请求传递 |
| 角色长期记忆、剧情状态 | brain | 以 `session_id` 为索引，由 Brain 持久化或重建 |
| TTS Provider / Voice ID / 音频参数 | voice-runtime | 不属于 Brain 的接口 |
| 测试凭据、部署地址 | 共同维护的 Secret/配置 | 不提交到 Git |

## 交互顺序（v1.0 同步文本协议）

```mermaid
sequenceDiagram
    participant C as Caller
    participant T as Twilio Conversation Relay
    participant V as voice-runtime
    participant B as brain

    T->>V: WebSocket setup / session id
    V->>B: POST /v1/reply {event:"session_start"}
    B-->>V: {reply_text, delivery}
    V->>T: text tokens / 说话
    T->>V: prompt: 来电者语音的文本
    V->>B: POST /v1/reply {event:"user_message", user_text}
    B-->>V: {reply_text, delivery, end_call}
    V->>T: text tokens / TTS 回复
    T-->>C: 合成语音
    Note over T,V: 通话结束
    V->>B: POST /v1/reply {event:"session_end"}
```

> 流式 token、断线重连、幂等重试和性能预算在联调时补充到契约/实现说明中；v1.0 先约定最小可用格式。

## 等待双方设计的决策

- NPC 最终角色与核心体验
- brain 的语言/框架、LLM 提供方、存储方式
- voice-runtime 的语言/框架、Twilio 凭证管理、公开部署平台
- TTS 提供方、Voice ID、语言与 `delivery` 到具体语音标签/SSML 的映射
- 目标延迟、并发、预算上限及测试方案
- 演示号码/外呼触发方式和评审测试流程

