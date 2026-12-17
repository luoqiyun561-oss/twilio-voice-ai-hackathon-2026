# Character Brain — 角色与交互大脑

> 负责人：**队友 A — [@luoqiyun561-oss](https://github.com/luoqiyun561-oss)**
> 状态：空骨架，待填充角色、Prompt、记忆与实现。

## 使命

让电话里的 NPC 有稳定、鲜活、可记住上下文的“灵魂”。只通过 [contracts/v1](../contracts/README.md) 对 voice-runtime 负责。

## 输入 / 输出

- 输入：`contracts/v1/request.schema.json`（`session_start` / `user_message` / `session_end`）
- 输出：`contracts/v1/response.schema.json`（`reply_text` + 供应商无关的 `delivery` + `end_call`）
- 不处理 Twilio、WebSocket、音频、TTS Voice ID。

## 独立开发与验收

- [ ] 文本 CLI 或本地 HTTP 服务：不接电话也能与角色对话
- [ ] 独立运行命令与依赖锁定（语言由负责人决定）
- [ ] 角色设定、Prompt 与回复策略版本化
- [ ] 会话记忆、角色状态或剧情状态方案（以 `session_id` 区分通话）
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
2. 说话风格、口癖、情绪范围、角色边界
3. 与来电者的关系、开场方式、是否可主动结束通话
4. 记忆策略（单通电话内 / 跨通话 / 仅会话摘要）
5. LLM 提供方与模型、系统提示、结构化输出方案
6. `delivery` 的取值约定与对应表演需求
7. 运行命令、环境变量清单、测试方式

## 完成定义

- 实现 `POST /v1/reply` 并通过 Schema 校验与本地契约测试。
- 提供可独立运行的说明和一件真实样例产物（如样例对话/测试报告）。
- 不包含任何真实 API Key、Token 或私有凭据。
