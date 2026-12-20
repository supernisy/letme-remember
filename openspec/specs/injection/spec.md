# injection

## Purpose

定义记忆如何「拼回」大模型的上下文：被动注入（会话开始时塞入索引目录）+ 主动查询（大模型按需调工具读正文），即「常驻索引 + 按需读正文」的混合模式。

## Requirements

### Requirement: 被动注入索引目录

会话开始时，宿主 SHALL 通过会话边界事件自动触发注入，把「索引文件」（记忆的一句话目录）按预算硬上限注入上下文，无需用户手动执行注入命令。

#### Scenario: 会话开始注入

- **WHEN** 宿主会话开始事件（如 SessionStart）触发
- **THEN** 宿主适配器 SHALL 自动注入 MEMORY.md 索引（每行一条记忆摘要），注入的是一句话目录而非全文

#### Scenario: 无宿主事件时手动注入

- **WHEN** 宿主未接入会话事件或需要手动触发
- **THEN** 系统 SHALL 仍提供手动注入方式作为兜底，结果与自动注入一致

### Requirement: 注入预算硬上限

注入内容 SHALL 有字节硬上限，防止撑爆上下文。

#### Scenario: 超预算截断
- **WHEN** 索引内容超过预算上限
- **THEN** 系统 MUST 按预算截断，优先保留高排序乘数（boost）记忆

### Requirement: 主动查询正文

大模型 SHALL 在需要时，主动调工具去磁盘读某条记忆的正文。

#### Scenario: 按需读正文
- **WHEN** 大模型需要某条记忆的完整内容
- **THEN** 它 MUST 通过工具按需读取该记忆正文，而非把全文预先塞进上下文

### Requirement: 注入路径确定性

被动注入路径 SHALL 不调模型、不会失败，是最稳的兜底。

#### Scenario: 注入不失败
- **WHEN** 系统执行被动注入
- **THEN** 该路径 MUST 是确定性的（不调模型、不依赖网络），作为保底路径

### Requirement: 多宿主注入一致性

同一份记忆仓库接入多个宿主时，各宿主的会话开始注入 SHALL 产出一致的内容（同一份索引、同一预算上限），不因宿主不同而注入不同记忆。

#### Scenario: 跨宿主注入一致

- **WHEN** 同一份记忆仓库被 WorkBuddy 与 DSH 两个宿主分别触发会话开始注入
- **THEN** 两者注入的索引内容 SHALL 一致，行为差异只存在于宿主的 hook 注册层

### Requirement: LLM 异常信息可诊断化

LLM 客户端在调用失败时 SHALL 在异常信息中附带 HTTP 状态码和响应体摘要（前 200 字符），使「为什么失败」可被定位，不再只报告笼统的「LLM 调用失败」。

#### Scenario: HTTP 错误携带状态码与摘要

- **WHEN** LLM API 返回 HTTP 4xx/5xx 错误
- **THEN** `LLMUnavailable` 异常消息 SHALL 包含 HTTP 状态码与响应体前 200 字符明文

#### Scenario: 网络/超时错误携带类型

- **WHEN** LLM API 调用发生网络错误或超时
- **THEN** `LLMUnavailable` 异常消息 SHALL 包含异常类型名（如 `TimeoutError`、`URLError`）
- **AND** `LLMUnavailable` 异常类型字段 SHALL 可通过 `exc.__cause__.__class__.__name__` 访问到原始异常类型

### Requirement: 注入行携带来源宿主

引擎生成的注入目录每行 SHALL 采用 `- <摘要> [<定位标识>|<写入宿主>]` 格式，宿主为空时以 `unknown` 占位，使多个宿主共享同一份库时能直接看出条目来源。

#### Scenario: 带宿主标签的注入行

- **WHEN** 索引中存在 `host=dsh` 的条目并生成注入目录
- **THEN** 对应行 SHALL 形如 `- <摘要> [<id>|dsh]`

#### Scenario: 无宿主条目的兜底

- **WHEN** 条目 `host` 为空
- **THEN** 注入行 SHALL 使用 `unknown` 作为宿主标签，不得输出空标签或报错
