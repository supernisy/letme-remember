# injection Specification Delta

## ADDED Requirements

### Requirement: LLM 异常信息可诊断化

LLM 客户端在调用失败时 SHALL 在异常信息中附带 HTTP 状态码和响应体摘要（前 200 字符），使「为什么失败」可被定位，不再只报告笼统的「LLM 调用失败」。

#### Scenario: HTTP 错误携带状态码与摘要

- **WHEN** LLM API 返回 HTTP 4xx/5xx 错误
- **THEN** `LLMUnavailable` 异常消息 SHALL 包含 HTTP 状态码与响应体前 200 字符明文

#### Scenario: 网络/超时错误携带类型

- **WHEN** LLM API 调用发生网络错误或超时
- **THEN** `LLMUnavailable` 异常消息 SHALL 包含异常类型名（如 `TimeoutError`、`URLError`）
- **AND** `LLMUnavailable` 异常类型字段 SHALL 可通过 `exc.__cause__.__class__.__name__` 访问到原始异常类型