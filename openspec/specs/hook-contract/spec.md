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

### Requirement: 同步钩子超时预算（总预算 + 硬截止）

位于用户输入路径上的同步阻塞型钩子（如 UserPromptSubmit）SHALL 以「总预算 + 硬 deadline」约束自身耗时，MUST NOT 以单次 I/O 或单次子进程超时替代总预算；最坏路径耗时 SHALL 小于宿主为该钩子配置的 timeout，并预留解释器启动与宿主机抖动开销。

#### Scenario: 下游半死时单次超时不得累加

- **WHEN** 钩子连接的下游服务已接受连接但迟迟不返回完整响应
- **THEN** 该阶段 SHALL 受一个按单调时钟计算的硬 deadline 约束，到期立即放弃并转入降级路径
- **AND** 单次 socket/子进程操作超时 SHALL 从属于该硬 deadline，循环内多次等待的累计耗时 MUST NOT 突破总预算

#### Scenario: 最坏路径低于宿主硬限

- **WHEN** 常驻服务无响应且本地兜底也慢
- **THEN** 钩子最坏耗时 SHALL 由「服务阶段硬 deadline + 兜底超时 + 进程开销」构成，且 < 宿主 `hooks.*.timeout`
- **AND** 宿主配置的 UserPromptSubmit timeout SHALL 不超过 5s，作为钩子自身卡死时的第二道上界

#### Scenario: 预算收紧不改变输出契约

- **WHEN** 超时预算收紧后正常召回
- **THEN** stdout SHALL 仍为合法 JSON 契约，注入预算与内容截断行为不变
- **AND** 超时放弃时 SHALL 静默放行（exit 0、不输出非契约内容），且常驻服务就绪时召回在秒级内完成

### Requirement: 常驻召回服务响应契约

常驻服务（127.0.0.1:7867，按行 JSON）的 `recall` 响应 SHALL 固定为 `{"ok":true,"results":[...]}`，失败为 `{"ok":false,"error":"..."}`；`results` 每项 MUST 包含 `id`、`abstract`、`type`、`score`、`semantic`、`host`、`path`。请求 MAY 携带 `"readonly": true`，服务端 MUST 透传为纯读召回（不写访问计数）。该契约 MUST 写入规范，不得只靠提示词口头约定。

#### Scenario: 正常召回响应结构

- **WHEN** 客户端向服务发送 `{"op":"recall","query":"...","limit":N}`
- **THEN** 服务 SHALL 返回单行合法 JSON，顶层为 `{"ok":true,"results":[...]}`，且每个结果项含 `id`、`abstract`、`type`、`score`、`semantic`、`host`、`path`

#### Scenario: 纯读请求不写访问计数

- **WHEN** 请求带 `"readonly": true`
- **THEN** 服务端 SHALL 以只读方式召回，访问计数表不发生变化

#### Scenario: 错误响应结构

- **WHEN** 请求的 `op` 未知或处理抛异常
- **THEN** 服务 SHALL 返回 `{"ok":false,"error":"..."}`，不得返回裸数组或非 JSON 文本

#### Scenario: 客户端可声明只读

- **WHEN** 调用方通过 `client_recall(query, limit, timeout, readonly=True)` 发起请求
- **THEN** 请求体 SHALL 带 `"readonly": true`
