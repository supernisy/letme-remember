# governance Specification Delta

## MODIFIED Requirements

### Requirement: 永不物理删除

记忆文件 SHALL 永不物理删除，只标记失效 + 归档。**修改**：失效记忆默认降权但不硬排除，仍可被检索到。

#### Scenario: 记忆失效不删除

- **WHEN** 一条记忆失效
- **THEN** 系统标记其失效（invalid_at），而非删除文件
- **AND** 失效记忆默认 SHALL 以 expired_penalty（默认 0.1）降权进入检索结果，NOT 硬排除
- **AND** 用户可通过 --as-of 查询任一历史时刻的有效记忆

#### Scenario: 归档离开检索面

- **WHEN** 失效记忆需要彻底移出检索
- **THEN** 系统将其归档到 archive 目录，文件仍在磁盘、可追溯
- **AND** 归档后的记忆 SHALL 被硬排除（因为用户已主动移出）