# injection Specification Delta

## ADDED Requirements

### Requirement: 注入行携带来源宿主

引擎生成的注入目录每行 SHALL 采用 `- <摘要> [<定位标识>|<写入宿主>]` 格式，宿主为空时以 `unknown` 占位，使多个宿主共享同一份库时能直接看出条目来源。

#### Scenario: 带宿主标签的注入行

- **WHEN** 索引中存在 `host=dsh` 的条目并生成注入目录
- **THEN** 对应行 SHALL 形如 `- <摘要> [<id>|dsh]`

#### Scenario: 无宿主条目的兜底

- **WHEN** 条目 `host` 为空
- **THEN** 注入行 SHALL 使用 `unknown` 作为宿主标签，不得输出空标签或报错
