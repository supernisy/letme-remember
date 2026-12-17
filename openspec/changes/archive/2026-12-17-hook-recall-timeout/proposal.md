# Proposal: 记忆召回钩子超时修复（UserPromptSubmit 被宿主 15s 硬限拦截）

## Why

UserPromptSubmit 钩子间歇性被宿主阻断，**同一条消息有时正常、有时被拦**。实测两次发生在 2026-12-16 22:14、22:18。报错原文：

```
UserPromptSubmit operation blocked by hook:
[C:/Users/super/.workbuddy/binaries/python/envs/default/Scripts/python.exe C:/Users/super/.workbuddy/hooks/hook_runner.py C:/Users/super/.workbuddy/hooks/lmr_recall.py]: Hook timed out after 15000ms
```

### 组件链路

宿主 `settings.json` 的 `hooks.UserPromptSubmit` → `hook_runner.py`（安全包装器，透传 stdin/stdout，目标 exit 2 才拦）→ `lmr_recall.py`（记忆召回）→ 优先常驻服务 `127.0.0.1:7867`（`mem.py serve`），失败降级本地 `mem.py inject`。

### 根因（三层叠加，缺一不至于爆）

1. `lmr_recall.py` 的 socket 用 `s.settimeout(2.0)`——这是「单次操作」超时，不是「总预算」。常驻服务半死（连上但不回完整行）时，`while b"\n" not in raw` 循环里每次 `recv` 都能耗 2 秒，多次累加无上限。
2. 本地兜底 `subprocess.run(..., timeout=10)` 给了 10 秒。
3. 两段相加 12 秒起跳，加两层 Python 解释器启动开销，贴着宿主硬限 15 秒，一次抖动就撞穿 → blocked by hook。

补充观察：改前实测健康路径 350~390ms（服务未监听、走兜底）；常驻服务加载向量模型要 30~50 秒，这期间发消息最易踩到半死连接。

## What Changes

以下修改均已在线上实施并备份（`*-20261217`）。

| 文件 | 改动 |
|---|---|
| `C:\Users\super\.workbuddy\hooks\lmr_recall.py` | ① `SERVE_TIMEOUT` 2.0 → 0.5（单次 socket 操作超时）；② 新增 `FALLBACK_TIMEOUT = 2.0`，兜底 `subprocess.run` 的 `timeout` 10 → 2；③ `_recall_from_serve()` 内新增 `deadline = time.monotonic() + 1.0`，`while` 循环里 `if time.monotonic() > deadline: return None`（堵住 recv 累加漏洞，socket 阶段硬上界 1s） |
| `C:\Users\super\.workbuddy\settings.json` | `hooks.UserPromptSubmit[0].hooks[0].timeout` 15 → 5（双保险：即便钩子卡死也只等 5s 放行） |

备份：`lmr_recall.py.bak-20261217`、`settings.json.bak-20261217`（同目录）。

## 验证结果

- `ast.parse` 语法通过；`settings.json` 中 timeout 读回为 5。
- 钩子输出契约未变：`{"continue":true,"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"..."}}`，记忆照常注入。
- 最坏路径从 12~16s 压到 ~3s（socket 1s + 兜底 2s + 开销），远低于宿主 5s 硬限，结构上不会再触发 15s 拦截。
- 拉起常驻服务、模型就绪后（监听 7867）实测回落到 1.1~1.2s。

## 遗留事项与建议（本次只归档，未改代码）

- **常驻服务启动等待**：由 SessionStart 用 Popen 异步拉起，模型加载 30~50s；这期间发消息走 2s 兜底，不会报错但会慢。若要消除这段等待，需把 SessionStart 改成同步等服务就绪，代价是会话启动慢 30~50s——当前权衡保留异步，未改。
- **通用规范**：同步阻塞型 hook 的超时预算必须设「总预算 + 硬 deadline」，不能用「单次操作超时」，否则循环累加会撞穿宿主硬限。已写入 `hook-contract` 规范（见 `specs/hook-contract/spec.md`，归档后并入 `openspec/specs/hook-contract/spec.md`）。
- **模板漂移风险（归档核对时发现）**：仓库内宿主适配器 `lmr/host/workbuddy.py` 的 `_recall_script` 模板仍是旧值（`SERVE_TIMEOUT = 2.0`、注册项 `"timeout": 15`），且 `install()` 每次重写 `lmr_recall.py`。若重新执行 host 安装，会把线上这次修复回滚。本次按要求未改代码，下次动该文件时须同步三处参数（`SERVE_TIMEOUT`、`FALLBACK_TIMEOUT` + `deadline`、注册 `timeout`）。

## Impact

- 运行时：只改 `~/.workbuddy/hooks/lmr_recall.py` 与 `~/.workbuddy/settings.json`；仓库代码未改。
- 契约：stdout JSON 结构与注入预算行为不变。
- 回滚：用同目录两份 `*-20261217` 备份覆盖即可恢复原状。
