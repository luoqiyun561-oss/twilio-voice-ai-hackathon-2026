# Voice Runtime — Twilio 电话语音运行时

> 负责人：**队友 B — [@xianlaiwushi27](https://github.com/xianlaiwushi27)**
> 状态：空骨架，待填充技术栈、Twilio 接入、音色与部署。

## 使命

让来电者通过普通电话，与一个有鲜明音色和表演的 NPC 实时对话。只通过 [contracts/v1.1](../contracts/README.md) 消费 Brain 的输出。

## 输入 / 输出

- Twilio：电话号码、TwiML、Conversation Relay（STT / TTS / 打断 / 轮次）；`setup` 提供 `callSid` 和来电号码，`interrupt` 提供 `utteranceUntilInterrupt`
- 对 Brain：`POST /v1.1/calls/{start,reply,interrupt,end}` 和 `/v1.1/callers/reset`；回复是 NDJSON 流
- 把 `text_delta.text` 边收边转成 Twilio `text` token；`is_last=true` 对应 Twilio `last:true`
- 用服务端密钥对 E.164 来电号码做 HMAC-SHA-256 得到 `caller_key`；不把原始号码发给 Brain
- 将 `delivery`（情绪/语速/非语言意图）映射为实际 TTS 参数或标签；无法映射时回退到默认值
- 收到 Twilio `interrupt`：立即关闭 Brain 回复流 → 调 `calls/interrupt` 回传 `spoken_text` → 等 ack 后才进行下一轮
- `reply_end.end_call=true` 时等播报完成后结束电话，再调 `calls/end` 保存记忆
- 不修改角色设定、不写角色 Prompt、不要求 Brain 理解 Twilio 私有格式

## 独立开发与验收

- [ ] 选定语言/框架与部署平台（本地、云主机、Serverless 等）
- [ ] 配置公开 WSS 端点接入 Twilio Conversation Relay
- [ ] 实现内置 `stub brain`：Brain 未完成时也能打通真实或模拟电话
- [ ] 配置 Twilio 测试号码、环境变量模板与启动脚本
- [ ] 选择 TTS 提供方、Voice ID、语言及表演标签映射
- [ ] 实现 NDJSON 流式读取、取消正在进行的 Brain 请求、打断回写
- [ ] 实现 `caller_key` HMAC 哈希及匿名来电的 `null` 处理
- [ ] 实测并记录：开场延迟、回复延迟、打断、异常恢复、挂断
- [ ] 提供供评审拨入的测试入口/号码及必要测试凭据

## 目录约定（可按实现调整）

| 路径 | 用途 |
| --- | --- |
| `src/` | Twilio WebSocket / 运行时 / TTS、STT 适配器源码 |
| `tests/` | 单元测试、stub brain 集成测试、本地通话模拟 |
| `fixtures/` | 脱敏的 Twilio 事件/请求响应样例（不含凭据） |
| `deploy/` | 部署配置、WSS/反向代理、环境变量说明 |
| `artifacts/` | 实测报告、延迟记录、公开测试入口、Demo 通话记录（脱敏） |

## 首先由 B 填写

1. 语言/框架、如何部署公网 WSS、本地 tunnel 方案
2. Twilio Conversation Relay 配置与号码设置
3. TTS 提供方、Voice ID、语言和 `delivery` 映射规则
4. 超时/断线/无 Brain 时的角色化兜底策略
5. `.env.example`、启动命令、测试用例
6. 评审如何拨入或在线触发外呼；页面登录墙凭据的保存与轮换

## 完成定义

- 提交 `contracts/v1.1` 的独立 stub 验证和至少一次真实来电测试证据（含打断回写、续档/重置）。
- 公开部署稳定可拨打；无凭据、Token 或私人号码泄漏。
- 音色与表演设定在 README 中说明，并记录可替换的提供方参数。
