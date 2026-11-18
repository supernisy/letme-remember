# cli Specification Delta

## ADDED Requirements

### Requirement: 编辑命令

系统 SHALL 提供 CLI 编辑命令，支持进入编辑模式、修改记忆字段、预览效果、退出存档。

#### Scenario: 编辑进入

- **WHEN** 用户执行 `mem.py edit --id <id>`
- **THEN** 系统 SHALL 自动保存 initial snapshot 并进入交互式编辑提示

#### Scenario: 编辑字段

- **WHEN** 在编辑模式下执行 `set conclusion "新结论"`
- **THEN** 系统 SHALL 暂存该修改，不落盘

#### Scenario: 预览效果

- **WHEN** 在编辑模式下执行 `preview "查询词"`
- **THEN** 系统 SHALL 用暂存值跑 recall，返回 Top-5 + 分值分解

#### Scenario: 退出存档

- **WHEN** 在编辑模式下执行 `save`
- **THEN** 系统 SHALL 写入最终版本并留档 final snapshot

### Requirement: 归档与解归档命令

系统 SHALL 提供 archive / unarchive CLI 命令。

#### Scenario: 归档

- **WHEN** 用户执行 `mem.py archive --id <id>`
- **THEN** 该记忆从 store 移到 archive，frontmatter 加 archived=true

#### Scenario: 解归档

- **WHEN** 用户执行 `mem.py unarchive --id <id>`
- **THEN** 该记忆从 archive 移回 store，去掉 archived 标记

### Requirement: 软删除命令

系统 SHALL 提供 soft-delete 命令替代 purge，purge 保留但引导至软删除。

#### Scenario: 软删除

- **WHEN** 用户执行 `mem.py soft-delete --id <id>`
- **THEN** 系统 SHALL 在 frontmatter 设 deleted=true，不物理删除文件

#### Scenario: purge 引导

- **WHEN** 用户执行 `mem.py purge --id <id>`
- **THEN** 系统 SHALL 输出提示「purge 已不推荐，建议使用 soft-delete。确认物理删除？[y/N]」
- **AND** 仅当用户确认 y 时才物理删除

### Requirement: 回退命令

系统 SHALL 提供 rollback 命令从备份恢复。

#### Scenario: 回退

- **WHEN** 用户执行 `mem.py rollback --id <id>`
- **THEN** 系统 SHALL 从 staging/backups/ 恢复该 ID 的最新一版备份
- **AND** 恢复后该条记忆回到该备份时刻的状态

### Requirement: 批量运维命令

系统 SHALL 提供批量归档、批量解归档、批量改类型命令。

#### Scenario: 批量归档

- **WHEN** 用户执行 `mem.py batch-archive --ids <id1> <id2> ...`
- **THEN** 系统 SHALL 操作前 snapshot tar，逐条归档，逐条报错
- **AND** 返回成功/失败计数

#### Scenario: 批量回退

- **WHEN** 用户执行 `mem.py batch-rollback --batch-id <id>`
- **THEN** 系统 SHALL 从 snapshot tar 恢复该批量操作前的状态