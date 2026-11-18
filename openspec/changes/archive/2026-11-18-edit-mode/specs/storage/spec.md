# storage Specification Delta

## ADDED Requirements

### Requirement: 备份目录结构与淘汰

系统 SHALL 在 staging/backups/ 目录下维护编辑备份，按双重过滤规则（每 ID ≤10 版 + ≤30 天）自动淘汰。

#### Scenario: 备份写入

- **WHEN** 系统执行一次编辑存档
- **THEN** SHALL 在 staging/backups/<id>--<timestamp>.bak.json 写入完整 frontmatter
- **AND** 备份文件编码为 UTF-8

#### Scenario: 双重过滤淘汰

- **WHEN** 某 ID 备份数 > 10 或某备份 > 30 天
- **THEN** 系统 SHALL 在执行下一次存档时自动淘汰符合条件的旧备份
- **AND** 淘汰操作不阻塞编辑存档本身

#### Scenario: shred 彻底清理

- **WHEN** 用户主动清除数据库中的 deleted=true 条目
- **THEN** 系统 SHALL 物理删除该记忆文件 + 所有关联备份
- **AND** git 历史中仍可追溯到该文件的上一个版本