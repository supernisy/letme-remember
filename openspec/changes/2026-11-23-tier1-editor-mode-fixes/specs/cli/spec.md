# CLI spec — purge 命令移除

## MODIFIED Requirements

### Requirement: 记忆删除统一走软删除
记忆的删除操作 SHALL 通过 soft-delete 执行（标记 deleted=true、文件不删、检索排除），物理删除 MAY 仅通过「清空回收站」入口执行。不再提供独立的 purge 命令。

#### Scenario: 用户执行 purge 命令
- **GIVEN** 已安装 letme-remember
- **WHEN** 用户执行 `mem.py purge`
- **THEN** 命令不存在，argparse 提示 `invalid choice: 'purge'`

#### Scenario: 用户执行 soft-delete
- **GIVEN** 存在一条活跃记忆
- **WHEN** 用户执行 `mem.py soft-delete <entry_id>`
- **THEN** 该记忆被标记为 deleted=true，文件不删除，检索不再返回该条目