# edit-mode Specification

## Purpose
TBD - created by archiving change 2026-11-18-edit-mode. Update Purpose after archive.

## Requirements

### Requirement: 编辑模式生命周期

系统 SHALL 提供编辑模式，用户在 GUI 或 CLI 中进入编辑状态后可反复修改记忆字段并实时预览检索效果，退出时自动存档。

#### Scenario: 进入编辑模式时自动备份

- **WHEN** 用户对一条记忆进入编辑模式
- **THEN** 系统 SHALL 自动生成一条 initial snapshot，保存该记忆当前的完整 frontmatter，存入 `staging/backups/<id>--<timestamp>.bak.json`
- **AND** initial snapshot 在用户退出编辑模式前不会被淘汰

#### Scenario: 编辑过程中持续调试

- **WHEN** 用户处在编辑模式中，修改 boost 值
- **THEN** 系统 SHALL 实时用当前未保存的参数值跑 recall，展示该记忆在指定查询词下的 Top-5 排名变化
- **AND** 此过程中不落盘、不改真实数据

#### Scenario: 退出编辑模式时存档

- **WHEN** 用户退出编辑模式
- **THEN** 系统 SHALL 将当前最终版本写入 frontmatter 文件
- **AND** SHALL 在 staging/backups/ 目录保留退出时的新一条备份记录

### Requirement: 编辑操作全维度

编辑模式 SHALL 支持以下操作，每项退出编辑模式时都存档：

#### Scenario: 修改结论

- **WHEN** 用户在编辑模式中修改 conclusion 字段
- **THEN** 退出时新结论写入 frontmatter，备份记录含旧结论

#### Scenario: 修改理由

- **WHEN** 用户在编辑模式中修改 reason 字段
- **THEN** 退出时新理由写入 frontmatter，备份记录含旧理由

#### Scenario: 调整排序权重

- **WHEN** 用户在编辑模式中拖动 boost 滑块
- **THEN** 退出时新 boost 值写入 frontmatter，备份记录含旧 boost
- **AND** boost 值 SHALL 在 [0, 10] 范围内

#### Scenario: 归档

- **WHEN** 用户在编辑模式中将记忆归档
- **THEN** 记忆文件从 store 目录移到 archive 目录，frontmatter 设 archived=true

#### Scenario: 解归档

- **WHEN** 用户在编辑模式中将已归档的记忆解归档
- **THEN** 记忆文件从 archive 目录移回 store 目录，frontmatter 去掉 archived 标记
- **AND** 解归档后若该记忆有 invalid_at 字段，仍保持已过期状态（解归档不改变时效）

#### Scenario: 软删除

- **WHEN** 用户在编辑模式中软删除一条记忆
- **THEN** 系统 SHALL 在 frontmatter 设 deleted=true，不物理删除文件
- **AND** 软删除的记忆不再进入检索结果
- **AND** purge 命令 SHALL 跳软删除（引导用户使用软删除，物理删除仅在「清空回收站」时执行）

### Requirement: 备份淘汰双重过滤

staging/backups/ 目录下的备份 SHALL 按「每 ID 最多 N 版」+「每版最久存 M 天」双重过滤自动淘汰。

#### Scenario: 数量上限淘汰

- **WHEN** 某记忆 ID 的备份数量超过 N（默认 10）版
- **THEN** 系统 SHALL 删除最早的一版备份

#### Scenario: 时间窗口淘汰

- **WHEN** 某条备份的创建时间超过 M（默认 30）天
- **THEN** 系统 SHALL 删除该备份

#### Scenario: 双重过滤同时生效

- **WHEN** 一条备份同时触发数量上限和时间窗口淘汰
- **THEN** 以先触发的条件为准删除，不重复删除
