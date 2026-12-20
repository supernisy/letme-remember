# 双端规则注入与协作信箱（WorkBuddy ↔ DSH）

## Why

WorkBuddy 能看到并修改 DSH 的上下文入口（`C:\dsh\AGENTS.md` 每会话自动加载、`~/.dsh/skills/` 技能、共享记忆库注入），而 WorkBuddy 自己的会话之间不互通。2026-12-20 这轮 DSH 完成了 `letme-remember` 的接入、清理与写入闸门，但没有走 OpenSpec，只靠回写文档事后补档；用户仍需在两端之间口头转述。缺口有三：

1. DSH 侧没有常驻的 OpenSpec 硬规则——两边同时开发时，DSH 改仓库可能绕过变更流程；
2. 两端之间没有固定信箱——WB 做完的事、要 DSH 配合的事，只能等用户转述；
3. 仓库根没有 `AGENTS.md`——任何 agent 进入 `C:\letme-remember` 都读不到项目级约定。

## What Changes

1. **仓库根新增 `AGENTS.md`**（仓库内，git 同步）：项目定位、双端分工与信箱路径、改仓库必走 OpenSpec 的 6 步硬规则、常用命令、记忆库防稀释纪律、常见坑。任何 agent 在仓库 cwd 工作都会读到。
2. **新增共享协作信箱（仓库外）** `C:\dsh\collab\`：`PROTOCOL.md`（协议单一权威）、`WB-TO-DSH.md`（WB→DSH 追加式）、`DSH-TO-WB.md`（DSH→WB 追加式）；固定消息模板、未读/已读状态、收件纪律。
3. **注入 DSH 常驻上下文（仓库外）**：
   - `C:\dsh\AGENTS.md` 追加「双端协作」段（开工先看信箱、改仓库必走 OpenSpec、推送纪律、防稀释、生效边界）；备份 `.bak-20261221-collab`。
   - 新增 DSH 技能 `~/.dsh/skills/openspec-workflow/SKILL.md`（触发词、6 步流程、四件套模板、校验排错、只读路线、常见错）。
4. **WB 侧落规则与共享记忆**：`~/.workbuddy/MEMORY.md` 追加双端协作段；LMR 记一条 `procedural`（`host=workbuddy`）让 DSH 当前活跃会话可按语义召回协议要点（不重启、不改会话文件）。

## Non-Goals

- 不改 `lmr/` 引擎代码与测试；不改 `dsh-lmr` 插件代码、`cordis.patch.yml`、`.env`、profile 配置。
- 不直接编辑任何 `session.v4.jsonl.zstd`（多帧 zstd，风险高且只影响单会话）。
- 不清理历史遗留的 8 个未归档旧变更（仅在信箱 #01 请 DSH 给建议）。
- 不改 `prompt-inject.md`、不做 DSH 进程重启。

## Impact

- 本仓库：新增 `AGENTS.md`、`openspec/changes/2026-12-21-wb-dsh-collab/*`、归档后 `openspec/changes/archive/2026-12-21-wb-dsh-collab/`。
- 仓库外（本机）：`C:\dsh\collab\*`、`C:\dsh\AGENTS.md`（+备份）、`~/.dsh/skills/openspec-workflow/SKILL.md`、`~/.workbuddy/MEMORY.md`、LMR 一条 procedural 记忆。
- 行为契约无变化 → 纯文档/流程变更，`openspec archive --skip-specs`。
