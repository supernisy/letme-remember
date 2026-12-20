# AGENTS.md — letme-remember 协作约定（每个 agent 开工先读）

> 适用：WorkBuddy、DSH、CodeBuddy 及任何在本仓库工作的 agent。本文件随仓库走 git；跨端信箱在本机 `C:\dsh\collab\`（见下）。

## 这是什么

**Let Me Remember**：CLI + GUI 的个人长期记忆库（Python）。仓库只放代码与规范；数据不在仓库里，默认在 `~/.letme-remember/data`（可用 `LMR_HOME` 整体搬移）。

- 行为契约真相源：`openspec/specs/`（21 个能力）
- 变更记录：`openspec/changes/`（归档在 `archive/`）
- 产物语言：`openspec/config.yaml` 要求 zh-CN；结构标题与 `SHALL/MUST/WHEN/THEN` 保持英文

## 双端协作（WorkBuddy ↔ DSH）

- **分工**：WorkBuddy = 方案 / 实现 / 归档 / 推送；DSH = 测试 / 执行 / 巡检 / 独立复核。两边都可能改仓库。
- **三处真相源**：本仓库（代码 + `openspec/`）→ LMR 共享记忆库 → 协作信箱 `C:\dsh\collab\`。
- **信箱**：`WB-TO-DSH.md`（WB 写、DSH 读未读）、`DSH-TO-WB.md`（DSH 写、WB 读未读）；**只追加**，读完把该条 `状态：未读` 改成 `状态：已读（读取方 日期）`。协议全文 `C:\dsh\collab\PROTOCOL.md`。
- **跨会话结论**写进 LMR 共享记忆（`python mem.py record ... --host workbuddy|dsh`），过时结论用 `supersedes=<旧id>` 取代；不要只留在聊天里。
- WorkBuddy 侧常驻规则：`~/.workbuddy/MEMORY.md`；DSH 侧常驻规则：`C:\dsh\AGENTS.md` + `~/.dsh/skills/openspec-workflow/SKILL.md`。
- 未说清的细节：自主决定并落档到本文件或对应变更，不要停下来问。

## 改仓库必走 OpenSpec（硬规则）

1. **先建变更**：`openspec new change <YYYY-MM-DD>-<slug>` → 在 `openspec/changes/<name>/` 写齐：
   - `proposal.md`：`Why` / `What Changes` / `Non-Goals` / `Impact`
   - `design.md`：有取舍或方案分叉时必写（`D1：…` 编号，写清为什么不选别的）
   - `specs/<capability>/spec.md`：行为契约有变化时写 delta（`## ADDED|MODIFIED|REMOVED Requirements` → `### Requirement: …` 正文带 `SHALL/MUST` → `#### Scenario:` 用 `WHEN/THEN`）
   - `tasks.md`：分组的 `- [ ] x.y 可验证动作` 清单
2. **校验**：`openspec validate <name> --strict` 通过才动手。
3. **实施**：按 tasks 逐项做，完成即勾 `[x]`；行为改动配测试（单测 `tests/unit/`，端到端 `tests/e2e/`）。
4. **全量测试**：`C:\Python314\python.exe -m pytest -q` 必须全绿（基线 350 passed / 20 subtests，2026-12-20）。
5. **归档**：`openspec archive <name> --yes`（纯文档/流程变更加 `--skip-specs`）。**谁干活谁归档，不许把 change 留在 `changes/`**。
6. **提交推送**：作者 `supernisy <supernisy@users.noreply.github.com>`；push 前先查远端（`git fetch` / `gh api repos/supernisy/letme-remember/commits/main --jq .sha`），不一致先同步；**不 force push**。

**唯一例外**：纯只读测试 / 审查 / 分析、不改仓库任何文件 → 不必建变更，但结论必须回写信箱或 `C:\dsh\DSH-PROGRESS.md`；一旦要落文件，先补建变更再动手。

## 常用命令

- 测试：`C:\Python314\python.exe -m pytest -q`（别用裸 `python`，缺 `pygments`）
- 入口：`python mem.py <cmd>` — `record` / `recall --readonly` / `check-duplicate` / `invalidate` / `queue` / `doctor` / `serve` / `inject` / `rebuild` / `undo`
- OpenSpec：`openspec list` / `openspec validate <name> --strict` / `openspec archive <name> --yes [--skip-specs]`
- 自检：`python mem.py doctor`（FAIL 时退出码 8，只读不改数据）

## 记忆库纪律

- 数据目录 `~/.letme-remember/data`（默认）：`store/` 永不物理删；失效走 `mem.py invalidate`；待审看 `mem.py queue`。
- **写前防稀释**：`python mem.py check-duplicate --abstract "…"` — 噪音形状退回；字符二元组相似度 ≥0.62 判同义、0.45–0.62 判近似；同义别重复写，取代带 `supersedes=<旧id>`。
- **读路径只读**：`mem.py recall --readonly` / `LMR_READONLY=1` / `LMR_SKIP_ACCESS_LOG=1`。
- `host` 只是来源标签（`workbuddy` / `dsh` / `manual`），两端维护同一份库；注入行格式 `- 摘要 [id|host]`。
- 一次性任务细节、运行时配置、凭据一律不入库。

## 常见坑

- `openspec archive` 报世界锁占用：看 `openspec/changes/archive/.openspec-archive.lock` 内 PID 是否已不存在（陈旧锁可删）；不要绕过。
- 随机根密钥以 `-` 开头：命令行用 `--key=` 形式传参。
- 归档后主规范没变：检查是否忘了 `specs/<cap>/spec.md` delta，或误用了 `--skip-specs`。
- `openspec/changes/` 遗留 8 个 2026-11 的未归档旧变更（历史遗留），**不要再新增未归档**。
