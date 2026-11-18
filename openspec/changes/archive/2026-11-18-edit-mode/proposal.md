# Proposal: 记忆编辑模式 + 配置管理 + 批量运维 + 蒸馏溯源

## Why

当前系统对记忆的修改能力只有破坏性的 invalidate/purge，没有「修」的能力。配置项只能手改 JSON。蒸馏链路（transcript→candidate→stored）无回溯。迭代中累积的 20 个配置项无法实时验证效果。

## What Changes

| 模块 | 变更 |
|---|---|
| **记忆编辑** | 新增编辑模式：进入→自动 initial snapshot→调试→退出存档。支持改 conclusion/reason/boost/归档/解归档/soft-delete。purge 废除，改 soft-delete（标记不删文件）。 |
| **配置管理** | GUI 参数面板：10 项参数用中文标签 + 滑块。mock 预览：拖参后即时看 Top-5 检索结果 + 分值分解。快捷查询词（access 表高频 Top-10）+ 自定义输入。 |
| **批量运维** | 批量归档/解归档/改类型 + 健康扫描。操作前 snapshot tar，双重过滤（≤3 次 + ≤30 天）自动淘汰。跨页面选择不分页限制，逐条操作+逐条报错。 |
| **蒸馏溯源** | 独立 trace 表：记录 source_file→llm_params→raw_candidate→approval→stored_id 完整链路。 |

## Capabilities

- **EditMode** (新增): 记忆编辑模式、备份、回退、实时预览
- **Trace** (新增): 蒸馏溯源链路
- **GUI** (修改): 配置面板、编辑模式 UI、批量运维 UI
- **CLI** (修改): edit/archive/unarchive/soft-delete/rollback/batch-* 命令
- **Storage** (修改): staging/backups/ 目录结构 + 双重过滤淘汰
- **Governance** (修改): purge→soft-delete

## Impact

- 破坏性变更: 无。purge 命令保留（标记 deprecated，跳 soft-delete），CLI 参数向后兼容。
- 数据迁移: 需创建 staging/backups/ 目录 + trace 表（首次启动时自动初始化）。
- 新增依赖: 无。