# Tasks: 记忆召回钩子超时修复

## 缺陷定位

- [x] 拿到宿主报错原文：`UserPromptSubmit operation blocked by hook: [... lmr_recall.py]: Hook timed out after 15000ms`
- [x] 确认间歇性：同一条消息有时正常有时被拦；实测 2026-12-16 22:14、22:18
- [x] 梳理链路：`settings.json` hooks.UserPromptSubmit → `hook_runner.py` → `lmr_recall.py` → 127.0.0.1:7867 / `mem.py inject`
- [x] 定位三层叠加根因：`s.settimeout(2.0)` 单次操作超时可在 recv 循环累加、兜底 `subprocess.run(timeout=10)`、合计 12s+ 解释器开销贴 15s 硬限
- [x] 基线实测：健康路径（兜底）350~390ms；常驻服务加载向量模型 30~50s 期间最易踩半死连接

## 修复（线上文件，均已备份 *-20261217）

- [x] `lmr_recall.py`：`SERVE_TIMEOUT` 2.0 → 0.5
- [x] `lmr_recall.py`：新增 `FALLBACK_TIMEOUT = 2.0`，兜底 `subprocess.run` timeout 10 → 2
- [x] `lmr_recall.py`：`_recall_from_serve()` 加 `deadline = time.monotonic() + 1.0`，循环内超时 `return None`
- [x] `settings.json`：`hooks.UserPromptSubmit[0].hooks[0].timeout` 15 → 5
- [x] 备份 `lmr_recall.py.bak-20261217`、`settings.json.bak-20261217`

## 验证

- [x] `ast.parse` 语法通过；`settings.json` timeout 读回 5
- [x] 钩子输出 JSON 契约未变，记忆照常注入
- [x] 最坏路径 ~3s（socket 1s + 兜底 2s + 开销）< 5s，结构上不再触发 15s 拦截
- [x] 常驻服务就绪（监听 7867）后实测 1.1~1.2s

## 规范归档

- [x] `hook-contract` 新增「同步钩子超时预算（总预算 + 硬截止）」要求，并归档并入 `openspec/specs/hook-contract/spec.md`
- [x] 故障与修复记录归档（本变更）；遗留项与模板漂移风险记入 `proposal.md`

## 遗留（未实施，仅记录，见 proposal.md）

- SessionStart 保持异步拉起常驻服务；模型就绪前走 2s 兜底，慢但不拦
- 仓库模板 `lmr/host/workbuddy.py` 未同步本次参数（`SERVE_TIMEOUT`、`FALLBACK_TIMEOUT`+`deadline`、注册 `timeout`），重跑 host 安装会回滚线上修复
