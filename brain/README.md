# Character Brain — 角色与交互大脑

> 负责人：**队友 A — [@luoqiyun561-oss](https://github.com/luoqiyun561-oss)**
> 状态：空骨架，待填充角色、Prompt、记忆与实现。

## 使命

让电话里的 NPC 有稳定、鲜活、可记住上下文的“灵魂”。只通过 [contracts/v1.1](../contracts/README.md) 对 voice-runtime 负责。

## 输入 / 输出

- 输入：`contracts/v1.1/requests.schema.json`：`calls/start`、`calls/reply`、`calls/interrupt`、`calls/end`、`callers/reset`
- 输出：NDJSON 回复流（`reply_start` → `text_delta`… → `reply_end`），由 `stream-events.schema.json` 校验
- 表演控制：每轮基调在 `reply_start.delivery`，分片可用 `text_delta.delivery` 覆盖
- 记忆：以 `caller_key` 关联跨通话档案；以 `spoken_text` 回写打断轮，`calls/end` 时保存
- 不处理 Twilio、WebSocket、音频、TTS Voice ID。

## 独立开发与验收

- [ ] 文本 CLI 或本地 HTTP 服务：不接电话也能与角色对话
- [ ] 独立运行命令与依赖锁定（语言由负责人决定）
- [ ] 角色设定、Prompt 与回复策略版本化
- [ ] 会话记忆、角色状态或剧情状态方案（以 `caller_key` 跨通话保存，`call_id` 区分当前通话）
- [ ] 流式生成：边生成边输出 `text_delta`，支持 `is_last`
- [ ] 打断：处理 `/calls/interrupt`，按 `spoken_text` 截断记忆；处理 `/calls/end` 持久化
- [ ] 挂断重拨续档、`caller_reset` 重开新档
- [ ] 角色文本评测：人设一致、记忆、抗出戏、错误兜底

## 目录约定（可按实现调整）

| 路径 | 用途 |
| --- | --- |
| `persona/` | 角色圣经、世界观、语言风格、禁止事项、示例对话 |
| `src/` | Brain 服务 / 模块源码 |
| `tests/` | 本地测试；不依赖 Twilio |
| `evals/` | 角色对话评测集与评测脚本 |
| `artifacts/` | 待交付的测试报告、样例对话、模型/提示词版本记录 |

## 首先由 A 填写

1. NPC 名称、身份、核心欲望、秘密、世界设定
2. 说话风格、口癖、情绪范围、角色边界（`delivery` 从 v1.1 的有限枚举中选择）
3. 与来电者的关系、开场方式、是否可主动结束通话
4. 记忆策略（跨通话档案、重置、单轮状态、打断修正）
5. LLM 提供方与模型、系统提示、结构化输出方案
6. `delivery` 的取值约定与对应表演需求
7. 运行命令、环境变量清单、测试方式

## 完成定义

- 实现 `v1.1` 的 `calls/start`、`calls/reply`（NDJSON 流）、`calls/interrupt`、`calls/end`、`callers/reset`，并通过 Schema 校验与本地契约测试。
- 提供可独立运行的说明和一件真实样例产物（如样例对话/测试报告）。
- 不包含任何真实 API Key、Token 或私有凭据。
