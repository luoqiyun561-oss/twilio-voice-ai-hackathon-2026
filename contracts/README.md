# Brain ↔ Voice Runtime 接口契约

> **状态：`v1.1-draft`（需要双方确认后冻结）**
> v1.1 取代 v1.0-draft：从一次性的同步 JSON 升级为可流式、可打断、可续接角色记忆的协议。
> 本文是人读版；机器校验以 `v1.1/` 下的 JSON Schema 为准。

## 1. 传输与边界

- 基础地址由环境变量配置，本地默认 `http://127.0.0.1:8780`。
- 所有请求和响应使用 UTF-8 JSON；流式响应为 **NDJSON**：每行一个 JSON 对象，每行以 `\n` 结束。
- Brain 和 Voice Runtime 是独立服务，不共享进程、内存或文件。Voice Runtime 不得 import Brain 内部代码。
- 仅本机回环地址开发时可不鉴权；非回环地址必须使用 `Authorization: Bearer <BRAIN_INTERNAL_TOKEN>`，缺失或错误返回 401 `UNAUTHORIZED`。Token 不进 Git、不进日志。
- Brain 不接触 Twilio 凭证、TwiML、WebSocket、音频或 TTS Voice ID。Voice Runtime 负责把 `delivery` 翻译为供应商参数。

## 2. 标识与字段

| 字段 | 含义 |
| --- | --- |
| `action` | 请求类型判别字段：`call_start` / `call_reply` / `call_interrupt` / `call_end` / `caller_reset`，必须与调用的路径一致 |
| `contract_version` | 固定 `"1.1"` |
| `request_id` | 一次请求的唯一编号；控制请求重试时必须复用同一 ID |
| `call_id` | 一次电话通话的标识，由 Voice Runtime 从 Twilio `callSid` 取得；重连时保持不变 |
| `caller_key` | 跨通话角色记忆的键：对 E.164 来电号码做 HMAC-SHA-256 后的小写十六进制，或 `null`。不得发送原始电话号码 |
| `turn_id` | 开场回复为 `0`；此后每次 `call_reply` 递增 1。被打断的回复仍占用它的 `turn_id` |
| `locale` | 可选 BCP-47 标签，如 `zh-CN` |

`caller_key` 必须由 Voice Runtime 用服务端密钥计算。来电隐藏、号码无效或测试无号码时为 `null`；为 `null` 时 Brain 不跨通话记忆，`reset` 返回 400。

## 3. `delivery`：供应商无关的表演意图

```json
{
  "emotion": "wary",
  "pace": "slow",
  "nonverbals": ["pause"]
}
```

- `emotion`：`neutral` / `calm` / `warm` / `playful` / `curious` / `hopeful` / `wary` / `tense` / `afraid` / `sad` / `angry` / `urgent`
- `pace`：`slow` / `normal` / `fast`
- `nonverbals`：可含 `sigh` / `laugh` / `gasp` / `whisper` / `pause`，不重复，可为空数组

`reply_start` 的 `delivery` 是本轮基调；`text_delta` 可带新的 `delivery`，从该分片开始覆盖后续语气。Voice Runtime 无法映射某个值时回退到 `neutral` / `normal` / `[]`，不得因此报错。

## 4. 五个动作

| 动作 | 方法与路径 | 成功响应 |
| --- | --- | --- |
| 通话开始／获取开场白 | `POST /v1.1/calls/start` | NDJSON 回复流 |
| 用户说完一轮 | `POST /v1.1/calls/reply` | NDJSON 回复流 |
| 用户打断播报 | `POST /v1.1/calls/interrupt` | JSON ack |
| 通话结束并持久化 | `POST /v1.1/calls/end` | JSON ack |
| 重置来电者存档 | `POST /v1.1/callers/reset` | JSON ack |

请求 Schema：[requests.schema.json](v1.1/requests.schema.json)。每个请求的完整示例在 `v1.1/examples/`。

### 4.1 `calls/start`

输入：`action="call_start"`, `contract_version`, `request_id`, `call_id`, `caller_key`，可选 `locale`。
返回：`turn_id=0` 的回复流。Brain 加载 `caller_key` 对应的档案（不存在则新建）并生成开场白。流正常以 `reply_end` 结束；`end_call=true` 表示说完就结束。

### 4.2 `calls/reply`

输入：`action="call_reply"`、以上公共字段，加上 `turn_id`（>=1）与 `user_text`（非空，Twilio 的转写文本）。
返回：`turn_id` 相同的回复流。Voice Runtime 一收到 `text_delta` 就把 `text` 作为 Twilio `text` token 转发，不要等完整回复。

### 4.3 `calls/interrupt`

输入：`action="call_interrupt"`、公共字段、`turn_id`（被打断的那轮；开场白为 `0`，用户轮次为 `>=1`）、`spoken_text`（Twilio `interrupt` 事件的 `utteranceUntilInterrupt`，实际已播出的内容；可能为空）、可选 `spoken_duration_ms`（`durationUntilInterruptMs`）。

**顺序是强制的：**

1. Twilio 通知 `interrupt`；
2. Voice Runtime **立即中止**当前回复流（关闭 HTTP 连接）并停止向 Twilio 转发文本；
3. Voice Runtime 调用 `calls/interrupt`，发送实际已播出的 `spoken_text`；
4. Brain 返回 ack 后，Voice Runtime 才可提交下一轮 `calls/reply`。

Brain 必须以 `spoken_text` 为准修正该轮助手记忆：丢弃已生成但未实际播出的尾部；即使回复流已经以 `reply_end` 正常结束，只要用户是在播报期间打断，也必须截断到 `spoken_text`。若回复流仍在进行中即被中止，Brain 不再发送 `reply_end`；无论流是否已结束，后续都以 `calls/interrupt` 的回写为最终依据。

### 4.4 `calls/end`

输入：`action="call_end"`、公共字段、`reason`（`caller_hangup` / `assistant_end` / `runtime_end` / `timeout` / `error` / `unknown`）、可选 `duration_ms`。
Brain 持久化本轮剧情与记忆后返回 ack。Voice Runtime 在通话结束阶段尽力调用；若网络已坏，Brain 仍必须把已完成轮次安全保存。

### 4.5 `callers/reset`

输入：`action="caller_reset"`, `contract_version`, `request_id`, `call_id`, 非空 `caller_key`。
Brain 清除该来电者的跨通话记忆/剧情进度并恢复新档，返回 ack。Voice Runtime 只能在显式测试命令或约定的语音口令（如 `reset story`）时调用，不能因普通对话自动触发。Brain 也可以在角色逻辑允许时内部重置，但必须返回一致结果。

## 5. NDJSON 回复流

响应头：`Content-Type: application/x-ndjson; charset=utf-8`，`Cache-Control: no-cache`。每个 JSON 对象后立即 flush。

| `type` | 必需字段 | 含义 |
| --- | --- | --- |
| `reply_start` | `contract_version`, `request_id`, `call_id`, `turn_id`, `delivery` | 流的第一个事件，给出本轮基调 |
| `text_delta` | `text`（非空，可为 1 个字）, `is_last`（布尔）, 可选 `delivery` | 逐片文本；`is_last=true` 表示本轮最后一个文本片 |
| `reply_end` | `contract_version`, `request_id`, `call_id`, `turn_id`, `end_call` | 流的最后一个正常事件 |
| `error` | `request_id`, `error`（同 HTTP 错误对象） | 流中途失败时的终止事件 |

顺序约束：`reply_start` 恰好一次 → 至少一个 `text_delta`，且恰好一个的 `is_last=true` → `reply_end` 恰好一次。若中途出错，改发一个 `error` 后关闭，之后不得再发 `text_delta` / `reply_end`。`end_call` 只在 `reply_end` 中。

Voice Runtime 必须把 `is_last=true` 的文本作为 Twilio 侧最后一个 token（`last:true`），不能额外发送空 token。收到 `reply_end` 且 `end_call=true` 时，等本轮音频播完再结束电话；最终是否挂断和如何挂断由 Voice Runtime 执行。

## 6. 错误、超时、重试

非流式失败：HTTP 非 200，响应体为 `{"error":{"code":"...","message":"...","retryable":false}}`。
流已开始后失败：发送 `{"type":"error","request_id":"...","error":{...}}` 并关闭连接。错误对象和 code 列表见 [error.schema.json](v1.1/error.schema.json)。

| HTTP | code | 场景 |
| --- | --- | --- |
| 400 | `BAD_REQUEST` | 字段无效、空用户文本、匿名重置等 |
| 401 | `UNAUTHORIZED` | 内部 Bearer Token 缺失或错误 |
| 404 | `NOT_FOUND` | 未知的 call/caller 上下文 |
| 408 | `TIMEOUT` | Brain 上游超时 |
| 422 | `UNPROCESSABLE` | 会话状态不允许该操作 |
| 500 | `INTERNAL` | Brain 内部错误 |
| 503 | `UPSTREAM_UNAVAILABLE` | LLM/工具等上游暂不可用 |

默认实现建议值（可配置，不是 Schema 强制）：首个 `text_delta` 超时 5 秒、相邻分片空闲超时 5 秒、整轮硬上限 30 秒；工程目标 p50 首个文本片 ≤1.5 秒。

- 在尚未向 Twilio 发送任何文本时失败：Voice Runtime 最多重试一次，复用同一 `request_id`；仍失败则说角色化的短兜底句。
- 已经向 Twilio 发过文本后不得重试旧回复（会重复说话）；停止转发、发短句收尾或等用户开口。
- 重试相同 `request_id` 时 Brain 不得重复应用用户消息或重复推进剧情；控制请求必须幂等。
- 流式超时也应关闭 Brain 连接，让 Brain 停止生成并丢弃未提交内容。

## 7. 版本与文件

- `v1.1-draft` 是当前唯一契约，取代未冻结的 v1.0-draft；双方确认后改为 `v1.1-frozen`。
- 兼容新增字段不改变已有语义；破坏性变更使用新的主版本路径。修改 contracts 必须双方确认并同步示例。
- 机器校验：`v1.1/requests.schema.json`、`v1.1/stream-events.schema.json`、`v1.1/ack.schema.json`、`v1.1/error.schema.json`。
- 示例：[call-start.request.json](v1.1/examples/call-start.request.json)、[reply.request.json](v1.1/examples/reply.request.json)、[reply.stream.ndjson](v1.1/examples/reply.stream.ndjson)、[interrupt.request.json](v1.1/examples/interrupt.request.json)、[call-end.request.json](v1.1/examples/call-end.request.json)、[reset.request.json](v1.1/examples/reset.request.json)。
