# Tasks

## 1. 协作信箱（仓库外 `C:\dsh\collab\`）

- [x] 1.1 新建 `C:\dsh\collab\PROTOCOL.md`：三方真相源、信箱格式与收件纪律、OpenSpec 硬规则、同步时机、防稀释纪律
- [x] 1.2 新建 `WB-TO-DSH.md`（首条 #01：规则已注入、改仓库走 OpenSpec、要 DSH 回执与旧变更建议）
- [x] 1.3 新建 `DSH-TO-WB.md`（表头 + 格式说明）

## 2. 注入 DSH 侧入口（仓库外）

- [x] 2.1 备份 `C:\dsh\AGENTS.md` → `.bak-20261221-collab`
- [x] 2.2 `C:\dsh\AGENTS.md` 追加「双端协作」段（看信箱 / 走 OpenSpec / 推送纪律 / 防稀释 / 生效边界）
- [x] 2.3 新建 DSH 技能 `~/.dsh/skills/openspec-workflow/SKILL.md`（触发词、6 步流程、模板、校验排错、只读路线）

## 3. 仓库 `AGENTS.md` 与 OpenSpec 落档

- [x] 3.1 新建 `C:\letme-remember\AGENTS.md`（项目约定、双端分工、OpenSpec 硬规则、命令、记忆纪律、常见坑）
- [x] 3.2 写本变更 proposal / design / tasks
- [x] 3.3 `openspec validate 2026-12-21-wb-dsh-collab --strict` 通过
- [x] 3.4 全量测试全绿：`C:\Python314\python.exe -m pytest -q`（350 passed, 20 subtests）
- [x] 3.5 `openspec archive 2026-12-21-wb-dsh-collab --yes --skip-specs`
- [x] 3.6 提交并先查远端再推送

## 4. WorkBuddy 侧规则与共享记忆

- [x] 4.1 `~/.workbuddy/MEMORY.md` 追加「双端协作」段（触发条件、信箱路径、生效边界）
- [x] 4.2 LMR 写前查重（`check-duplicate`）→ `record --type procedural --host workbuddy` 写入协议要点记忆
