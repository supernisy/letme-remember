# hook-contract Specification Delta

## ADDED Requirements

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
