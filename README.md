# Twilio Voice AI Hackathon 2026 — Voice-First NPC

> **状态：Brain 占位 MVP 已实现；Voice Runtime 待实现。** 契约仍是 **v1.1-draft**；Brain 已支持 NDJSON 流式回复、打断回写、跨通话记忆与 reset，真实角色/剧情待填。

- GitHub 仓库：<https://github.com/luoqiyun561-oss/twilio-voice-ai-hackathon-2026>
- 参赛赛事：[Twilio Voice AI Hackathon](https://twilio.devpost.com/)（2026-12-01 — 2027-01-25 PT）
- 参赛赛道：**Track 2 — The Voice-First NPC**
- 方向：**语音悬疑／营救 NPC**
- 团队：2 人，使用 GitHub 协作
- 官方活动页文本：[docs/twilio-devpost-page.md](docs/twilio-devpost-page.md)

## 一句话定位

> **待填：一句话说明这个 NPC 是谁、给谁打电话、会带来什么体验。**

## 两条主线，独立推进

| 子项目 | 负责人 | 独立产物 | 不负责 |
| --- | --- | --- | --- |
| [brain/](brain/) — 角色与交互大脑 | 队友 A：[@luoqiyun561-oss](https://github.com/luoqiyun561-oss) | 人设、Prompt、记忆、剧情/工具逻辑、回复协议、文本评测 | Twilio 接入、音频、部署电话 |
| [voice-runtime/](voice-runtime/) — 电话语音运行时 | 队友 B：[@xianlaiwushi27](https://github.com/xianlaiwushi27) | Twilio 号码、Conversation Relay WebSocket、TTS 音色/表演、打断、延迟、部署、通话日志 | 角色设定、剧情和 Prompt |
| [contracts/](contracts/) | 两人共同变更 | v1.1 HTTP 流式契约、Schema、示例 | 具体业务实现 |
| [integration/](integration/) | 联调时共同维护 | 集成测试、联调脚本、Demo 流程 | 各自内部实现 |

```text
来电者
  │  普通电话
  ▼
Twilio 号码 → Conversation Relay（STT / TTS / 打断 / 轮次）
                         │ WebSocket 文本事件
                         ▼
                  voice-runtime（队友 B）
                         │ HTTP/1.1 + NDJSON  /v1.1/calls/*
                         ▼
                  brain（队友 A）→ LLM / 角色记忆 / 剧情 / 工具
```

完整架构与边界见 [docs/architecture.md](docs/architecture.md)，协作规则见 [docs/team-workflow.md](docs/team-workflow.md)。

目录所有权记录在 [.github/CODEOWNERS](.github/CODEOWNERS)；详细工作流和分支命名见 [docs/team-workflow.md](docs/team-workflow.md)。

## 快速开始

```powershell
# Brain（默认 placeholder 后端，不需要 API Key）
cd brain
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m npc_brain

# Brain 测试
.\.venv\Scripts\python.exe -m pytest

# Voice runtime
cd voice-runtime
# TODO: 填入安装、环境变量、Twilio 测试号码、运行与测试命令
```

完整 Brain 运行说明（含 Gemini 配置）见 [brain/README.md](brain/README.md)。

## 各自先填写的内容

### 队友 A — brain

- [ ] 确定角色身份、世界背景、核心欲望、秘密、说话风格与禁忌
- [ ] 写系统提示词、记忆策略、对话状态与失败兜底
- [ ] 定义可选的剧情事件/工具及其超时和错误语义
- [x] 实现 `contracts/v1.1` 的流式 Brain 服务（start / reply / interrupt / end / reset）
- [x] 以 `caller_key` 保存跨通话记忆，支持挂断重拨续剧情和 reset 重开
- [x] 被打断时按 `spoken_text` 回写并截断未说完的助手记忆
- [ ] 准备角色文本评测集（口吻一致性、记忆、越狱/出戏测试）
- [ ] 将可交付版本、测试报告和样例输出放入 `brain/artifacts/`

### 队友 B — voice-runtime

- [ ] 选定实现语言与运行时，公开 WSS 地址和部署方式
- [ ] 配置 Twilio 号码与 Conversation Relay
- [ ] 选定 TTS 提供方、Voice ID、语言、稳定度/相似度和表演参数映射
- [ ] 只依赖 `contracts/v1.1` 与本地 stub brain 即可独立跑通真实来电
- [ ] 实现 NDJSON 流式转发、打断取消并回写 `spoken_text`、来电者 `caller_key` 哈希
- [ ] 记录首字延迟、打断、断线、挂断和错误处理，准备测试号码/测试入口
- [ ] 将部署说明、配置模板和通话测试证据放入 `voice-runtime/artifacts/`

### 共同完成

- [ ] 填写实际角色名与项目名
- [ ] 评审并冻结接口契约 v1.1
- [ ] 联调流式回复、打断回写记忆、挂断重拨续剧情、reset 重开
- [ ] 联调真实来电 → brain → 语音回复
- [ ] 公开部署并验证评审可拨打
- [ ] 写项目说明、架构图和 3 分钟演示视频脚本
- [ ] 录制并上传公开 YouTube 演示视频
- [ ] 在 Devpost 选择 Track 2 并提交

提交要求核对见 [docs/submission-checklist.md](docs/submission-checklist.md)。

## 环境与密钥

- 不提交 `.env`、Twilio Auth Token、API Key、私有 Prompt 以外的敏感数据。
- 所有凭据只放环境变量或部署平台 Secret；`.env.example` 只写变量名。
- 每个子项目的运行说明和依赖锁定文件由各自负责人补齐。

## 许可

本项目采用 [MIT License](LICENSE)。参赛提交要求公开仓库顶部显示开源许可证。
