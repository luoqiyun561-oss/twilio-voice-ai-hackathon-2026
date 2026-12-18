# GitHub 协作与分工约定

## 1. 所有权

| 路径 | 负责人 | 规则 |
| --- | --- | --- |
| `brain/` | 队友 A：[@luoqiyun561-oss](https://github.com/luoqiyun561-oss) | A 直接在功能分支修改；B 只读/提 issue |
| `voice-runtime/` | 队友 B：[@xianlaiwushi27](https://github.com/xianlaiwushi27) | B 直接在功能分支修改；A 只读/提 issue |
| `contracts/v1.1/` | 双方共同 | 任何修改需两人确认并同时更新 Schema、示例和版本状态 |
| `integration/` | 双方共同 | 联调阶段共同维护 |
| 根 README、docs、LICENSE | 双方共同 | 不随意覆盖对方内容 |

所有权同时写入 [`.github/CODEOWNERS`](../.github/CODEOWNERS)。以后因为角色/分工变化需要调整时，在 PR 中明确记录。

## 2. 分支与 PR

- `main` 始终可运行、可演示；只通过 PR 合并，不直接 push。
- 各自从 `main` 开分支：
  - Brain：`brain/<short-topic>`
  - Voice：`voice/<short-topic>`
  - 契约/集成：`integration/<short-topic>`
- 短分支只为一个明确改动服务，合并后删除；不在长期个人分支上积累大量改动。
- 每个 PR 只做一个小目标，写清：改了什么、怎么独立测试、是否需要更新契约。
- 不把对方目录的大规模格式化混进自己的功能 PR。
- 不在代码中写入 `.env`、Token、API Key、电话号码或私有凭据。

### GitHub 上已设置的 `main` 规则

- 合并前必须开 PR，至少 **1 个 approving review**；
- 需要 **Code Owner** 的审核（由 `.github/CODEOWNERS` 决定）；
- 最新一次 push 后仍需另一人批准、新提交会作废旧批准；
- 合并前所有 PR 对话须解决；
- 禁止 force push 和删除 `main`；
- 仓库所有者保留管理员紧急绕过权限，但日常开发同样走 PR；
- 等首次实现提交后，再将测试命令接入 CI 并设为 required status check。

典型流程：

```powershell
# A 在 brain 功能分支工作
git switch main
git pull
git switch -c brain/persona-draft
# 修改 brain/ 后提交并推送
git push -u origin brain/persona-draft

# B 在 voice 功能分支工作
git switch main
git pull
git switch -c voice/relay-stub
# 修改 voice-runtime/ 后提交并推送
git push -u origin voice/relay-stub
```

然后在 GitHub 从各自分支创建 PR 到 `main`；跨目录的 `contracts/`、`integration/` 改动由两人在 PR 中确认。

## 3. 独立可运行标准

### Brain 独立验收

- 不启动 Twilio 也能通过本地 HTTP 请求/CLI 测试角色。
- 至少提供：`calls/start`、`calls/reply`（NDJSON 流）、`calls/interrupt`、`calls/end`、`callers/reset`。
- 独立验证跨通话记忆、打断截断、reset，以及流事件顺序（先 start、最后 last、正常 end）。
- 有自己的测试数据与角色评测，结果存入 `brain/artifacts/`。

### Voice Runtime 独立验收

- 没有真实 Brain 时，用本地 stub 依次发 `reply_start` / `text_delta` / `reply_end`，即可打通 Twilio 电话。
- 能独立测试：真实呼入、流式转发、首句延迟、TTS 发声、打断取消并回写、结束通话。
- 有自己的配置模板、部署说明、日志证据存入 `voice-runtime/artifacts/`。

## 4. 契约优先

1. 先确认并冻结 `contracts/v1.1/`，再各自写实现；当前状态为 `v1.1-draft`。
2. 修改接口时：先改 Schema 与示例 → 双方确认 → 再改实现。
3. 兼容新增字段不改变已有语义；破坏性变化使用新主版本路径。
4. 集成测试只调用契约，不直接 import 对方内部代码。

## 5. 联调节点

- [ ] 里程碑 0：双方确认角色方向和 v1.1 流式契约
- [ ] 里程碑 1：Brain 文本服务可运行；Voice Runtime 用 stub 打通真实来电
- [ ] 里程碑 2：真实电话 → Voice Runtime → Brain → TTS 全链路
- [ ] 里程碑 3：公开部署、测试号码、错误/断线兜底
- [ ] 里程碑 4：Demo 脚本、3 分钟视频、提交材料

## 6. 提交前保密检查

```powershell
git status
git grep -n -I -E "AC[0-9a-f]{32}|SK[0-9a-f]{32}|BEGIN (RSA |OPENSSH )?PRIVATE KEY|TWILIO_AUTH_TOKEN=.+|GEMINI_API_KEY=.+|OPENAI_API_KEY=.+"
```

命中的内容一律移除并轮换凭据；只提交 `.env.example`。
