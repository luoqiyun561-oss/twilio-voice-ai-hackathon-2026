# Brain ↔ Voice Runtime 接口契约

> **状态：v1.0-draft**。双方确认后冻结，再由各自实现填充。

## 传输

- 协议：HTTP/1.1，JSON UTF-8
- 方法/路径：`POST /v1/reply`
- 请求/响应类型：`application/json`
- 默认本地开发地址：`http://127.0.0.1:8780/v1/reply`（由 Brain 负责实现，部署地址由环境变量配置）
- Brain 和 Voice Runtime 分别独立运行、独立部署；生产环境不得依赖本机文件共享。
- 生产环境是否加内部鉴权由部署方案决定；凭据不进 Git、不在日志打印。

## 请求

```json
{
  "contract_version": "1.0",
  "request_id": "req-0001",
  "session_id": "call-session-001",
  "turn_id": 1,
  "event": "user_message",
  "user_text": "喂，你是谁？",
  "locale": "zh-CN"
}
```

字段定义见 [request.schema.json](v1/request.schema.json)。

- `session_start`：Voice Runtime 在通话建立、收到第一句用户输入前发送，获取角色开场白。
- `user_message`：每次轮次切换且用户说完后发送；`user_text` 不能为空。
- `session_end`：电话结束时发送，Brain 用来收尾/保存记忆；`reply_text` 通常为空。
- `request_id` 在一次通话内唯一；相同 `request_id` 的重发应返回同一结果（幂等）。
- `turn_id` 从 0 开始：`session_start` 为 0，之后每个事件递增。

## 成功响应（HTTP 200）

```json
{
  "contract_version": "1.0",
  "request_id": "req-0001",
  "session_id": "call-session-001",
  "turn_id": 1,
  "reply_text": "这么晚还打电话来……你确定想知道我是谁？",
  "delivery": {
    "emotion": "wary",
    "pace": "slow",
    "nonverbals": ["pause"]
  },
  "end_call": false
}
```

字段定义见 [response.schema.json](v1/response.schema.json)。

- `delivery` 是供应商无关的表演意图，由 Voice Runtime 映射到 ElevenLabs 标签 / SSML / 其他 TTS 参数。
- Brain 只决定“说什么 + 怎么说（意图）”；Voice Runtime 决定具体音色、TTS 标签和音频发送。
- 语音运行时不得要求 Brain 返回音频文件或 Twilio 专有标签。
- v1.0 先返回完整 JSON；流式 token 扩展由 v1.1 以向后兼容方式增加。

## 错误响应

非 200 时返回：

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "user_text must be non-empty for user_message",
    "retryable": false
  }
}
```

常见状态：

| HTTP | code | 含义 |
| --- | --- | --- |
| 400 | `BAD_REQUEST` | 字段无效/事件与文本不匹配 |
| 408 | `TIMEOUT` | 上游超时 |
| 422 | `UNPROCESSABLE` | 语义无法处理（如会话已失效） |
| 500 | `INTERNAL` | Brain 内部错误 |
| 503 | `UPSTREAM_UNAVAILABLE` | LLM/工具等上游暂不可用 |

Voice Runtime 需在 Brain 超时或 5xx 时维持角色不崩溃，使用角色化的短句兜底；不得把堆栈、密钥或原始异常读给来电者。

## 版本与变更

- 当前版本：`1.0`（草案）。字段稳定后冻结。
- 新增可选字段且保持旧请求/响应的兼容性=小版本兼容扩展。
- 删除字段、改语义、改端点=破坏性变更，新建 `/v2`。
- 两人确认后才能改 `contracts/v1`；各自实现不得偷偷扩展对方必须理解的字段。

## 示例

- [请求：开场](v1/examples/request.session_start.json)
- [请求：用户说话](v1/examples/request.user_message.json)
- [响应：用户说话](v1/examples/response.user_message.json)
- [响应：错误](v1/examples/error.json)

