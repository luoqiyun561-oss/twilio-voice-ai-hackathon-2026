# 架构与职责边界

> 状态：按 v1.1 分工方案更新；契约仍是 `v1.1-draft`，实现由两位负责人补全。

## 系统上下文

```text
来电者
  │ PSTN
  ▼
Twilio 号码 / Conversation Relay
  │ 负责 STT、TTS、打断检测、轮次管理
  │ WebSocket 事件：setup / prompt / interrupt / dtmf
  ▼
voice-runtime（队友 B）
  │ 独立的 HTTP/1.1 服务
  │ POST /v1.1/calls/{start,reply,interrupt,end} · callers/reset
  │ 回复流：application/x-ndjson
  ▼
brain（队友 A）
  │ 人设 / 流式回复 / 玩家记忆 / 剧情状态 / 工具
  ▼
LLM / 持久化存储
```

A 与 B 是两个独立进程/服务。A 暴露可独立部署和测试的 Brain API，B 不得 import A 的内部模块；两者只通过 [contracts/v1.1](../contracts/README.md) 连接。这样既是代码边界，也是运行与部署边界。

## 组件职责

### brain（队友 A）

- 角色人设、世界知识、说话风格、剧情推进和边界。
- 以 `caller_key` 关联跨通话的玩家记忆与剧情进度，支持 `callers/reset` 重开。
- 生成开场白和逐轮回复，流式返回 `reply_start` / `text_delta` / `reply_end`。
- 输出供应商无关的 `delivery`，不处理 Twilio 标签、音频或音色。
- 处理 `calls/interrupt`：以实际已播出的 `spoken_text` 为准截断助手记忆。
- 处理 `calls/end`：保存本轮已完成内容和剧情进度。
- 可在本地用 HTTP 客户端与文本 CLI 独立测试。

不负责：Twilio 凭证、电话号码、音频、WebSocket、TTS Voice ID、云部署。

### voice-runtime（队友 B）

- Twilio 号码、TwiML、Conversation Relay WebSocket、重连和公网部署。
- 从 `setup` 取得 `callSid` 和来电号码；把来电号码用 HMAC-SHA-256 转为 `caller_key`，不向 A 发送原始号码。
- 调用 `calls/start`、`calls/reply`，边接收 NDJSON 边向 Twilio 转发 `text` token。
- 把 `delivery` 映射为所选 TTS 提供方的声音参数、SSML 或音频标签。
- 收到 Twilio `interrupt` 后：立即中止 A 的回复流 → 调 `calls/interrupt` 回传实际已播出的 `spoken_text` → 收到 ack 后才接受下一轮。
- 根据 `reply_end.end_call` 执行挂断，随后尽力调用 `calls/end`。
- 超时、断线、无文本时的角色化兜底；提供 `stub brain` 和真实拨打测试。

不负责：角色 Prompt、剧情和角色记忆内容。

### contracts（共同）

- `v1.1` 五个动作、NDJSON 流事件、JSON Schema、示例和错误格式。
- 强约束：流式、打断取消 + 回写、来电者持久化标识、版本与兼容规则。

## 状态归属

| 状态 | 归属 | 说明 |
| --- | --- | --- |
| Twilio CallSid、WebSocket 连接 | voice-runtime | `setup.callSid` 作为契约的 `call_id` |
| 来电号码 → `caller_key` | voice-runtime | HMAC-SHA-256；不发送原始号码，不跨调用变化 |
| `request_id`、`turn_id` | 双方约定 | `turn_id` 开场为 0，每个新用户轮次递增 |
| 角色记忆、剧情进度 | brain | 以 `caller_key` 索引，跨通话延续；`calls/end` 时保存 |
| 当前轮已播出文本 | voice-runtime → brain | 中断时由 `spoken_text` 回写，brain 负责截断记忆 |
| TTS 提供方、Voice ID、音频标签 | voice-runtime | 不属于 Brain 的接口 |
| 密钥、Token、部署地址 | 双方各自的本地配置/平台 Secret | 不进 Git、不进日志 |

## 交互顺序（v1.1 流式协议）

```mermaid
sequenceDiagram
    participant C as Caller
    participant T as Twilio Conversation Relay
    participant V as voice-runtime
    participant B as brain

    T->>V: setup (callSid, from)
    V->>B: POST /v1.1/calls/start (caller_key)
    B-->>V: NDJSON: reply_start → text_delta... → reply_end
    V->>T: text tokens（边收边转发）
    T->>V: prompt (voicePrompt, lang, last)
    V->>B: POST /v1.1/calls/reply (turn_id=1, user_text)
    B-->>V: NDJSON 回复流
    V->>T: text tokens
    alt 用户打断
        T->>V: interrupt (utteranceUntilInterrupt)
        V->>B: 关闭回复流（取消生成）
        V->>B: POST /v1.1/calls/interrupt (spoken_text)
        B-->>V: ack
    end
    T->>V: 通话结束
    V->>B: POST /v1.1/calls/end
    B-->>V: ack（保存记忆）
```

## 硬约束

1. 所有回复都以 NDJSON 流返回；Voice Runtime 不等待整段回复。
2. 被打断时严格按“取消生成 → 回写实际播出的文本 → ack → 下一轮”执行。
3. `caller_key` 只能是 HMAC 结果或 `null`；隐私和存档清理由双方共同遵守。
4. A 独立服务，不使用同进程 import 作为集成方式。

## 等待双方设计的决策

- NPC 最终角色、剧情与开场（suspense/rescue 方向已定，细节由 A 填）。
- Brain 的语言/框架、LLM 提供方、持久化方式。
- Voice Runtime 的语言/框架、部署平台、WSS 隧道方案。
- TTS 提供方、Voice ID、语言与 `delivery` 到具体语音标签/SSML 的映射。
- 实测后的首字延迟、超时与并发预算。
- 演示号码/外呼触发方式、3 分钟视频脚本。
