# Design: WorkBuddy 钩子链路修复

## Context

WorkBuddy 的 hook 合约要求 UserPromptSubmit 钩子 stdout 必须为 JSON：
```json
{"continue":true,"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"..."}}
```
当前 `lmr_recall.py` 输出纯文本，导致宿主解析不到、注入为 None。Stop 钩子的蒸馏结果 stdout 被导向 DEVNULL，100% 丢弃。

## Goals

1. 召回 stdout 输出合约 JSON
2. 蒸馏结果写入 staging 文件而非丢弃
3. LLM 异常可诊断（带状态码/摘要）
4. 服务日志 UTF-8 编码 + 端口探测

## Decisions

### D1: 注入内容何时截断

**选择**：在 `additionalContext` 文本中截断（而非在 JSON 外层截断）。JSON 本身必须完整，`additionalContext` 值按 boost 排序后截断至 `injection_budget_bytes`（默认 8192）。

### D2: 蒸馏结果暂存路径

**选择**：写入 `staging/` 下带时间戳的文件（如 `staging/hook-candidates-20261118T134500.json`），不在 hook 内自动入库。入库由用户手动 `mem propose` 或后续 Scheduled 钩子处理。保留 `--dry-run` 参数语义不变（只产候选不落库），但 hook 里改为不走 dry-run，产 `--json-output` 写入文件。

### D3: 蒸馏输出格式

**选择**：新增 `batch-distill --json-output <path>` 参数，把候选 JSON 直接写入指定文件（而非 stdout）。这样 hook 可以 `Popen(batch-distill --json-output staging/candidates-xxx.json)`，不需要 capture stdout。

### D4: LLM 异常信息粒度

**选择**：HTTP 4xx/5xx 携带 `状态码 + 响应体前 200 字符`；网络/超时携带 `异常类型名`。不包含 API key、不包含完整 transcript。

### D5: 端口探测实现

**选择**：用 `socket` 模块做 TCP connect 快速探测（超时 0.5s），连接成功说明服务已在运行。不做 HTTP GET 探测（避免状态依赖）。

## Risks

- 召回输出从纯文本变 JSON：若有其他工具直接 pipe `lmr_recall.py` 做纯文本解析，会坏。但目前无此类消费者。
- `batch-distill` 新增 `--json-output` 参数：不影响现有调用方（`--dry-run` 行为不变）。