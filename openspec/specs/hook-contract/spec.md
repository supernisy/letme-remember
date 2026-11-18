# hook-contract Specification

## Purpose
TBD - created by archiving change 2026-11-18-hook-fix. Update Purpose after archive.

## Requirements

### Requirement: UserPromptSubmit 输出 JSON 契约

UserPromptSubmit 钩子脚本 SHALL 通过 stdout 输出合法 JSON，符合 WorkBuddy 宿主合约格式。宿主解析不到该格式时，本轮上下文注入为 None。

#### Scenario: 正常召回格式

- **WHEN** UserPromptSubmit 钩子成功召回 N 条记忆
- **THEN** stdout SHALL 输出 `{"continue":true,"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"..."}}`，其中 additionalContext 为记忆摘要文本。`ensure_ascii=False`。

#### Scenario: 无结果或异常静默放行

- **WHEN** 钩子脚本无法读取 prompt、无法连接到服务、或召回结果为空
- **THEN** SHALL exit 0 且不输出任何内容到 stdout（宿主收到空输出即放行，不阻塞用户对话）

#### Scenario: 降级路径同格式

- **WHEN** 常驻服务不可用，走本地关键词兜底（`mem.py inject --query`）
- **THEN** SHALL 仍输出相同 JSON 结构，`additionalContext` 内容 SHALL 符合 `injection_budget_bytes`（默认 8192）预算，超出部分按 boost 排序截断

### Requirement: 注入预算硬约束

注入到上下文的记忆摘要文本 SHALL 有字节硬上限 `injection_budget_bytes`（默认 8192），且超出时优先保留高 boost 条目。

#### Scenario: 超预算截断

- **WHEN** 召回的 N 条记忆摘要总字节数超过 `injection_budget_bytes`
- **THEN** SHALL 按 boost 降序排列后截断至预算内，截断处标注「已截断 N 条」
- **AND** 截断后的输出字节数 ≤ `injection_budget_bytes`
- **AND** 截断后条目数 < 截断前条目数
- **<!-- invariant --> 增大预算 2x 后条目数不减少；boost 最高条目在所有 budget 值下均出现**

#### Scenario: 预算内全部注入

- **WHEN** 召回的 N 条记忆摘要总字节数 ≤ `injection_budget_bytes`
- **THEN** SHALL 全部注入，不截断
