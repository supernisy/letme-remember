# cli Specification Delta

## ADDED Requirements

### Requirement: doctor 活跃条目计数排除软删除条目

`doctor` 的「条目」检查 SHALL 只把 `deleted: true` 之外的 store 文件计为活跃条目，与索引 `live` 口径（`archived=0 AND deleted=0`）一致；frontmatter 解析失败的文件 SHALL 仍计为活跃，不得据此静默跳过。

#### Scenario: 存在软删除条目时不误报索引漂移

- **WHEN** store 中存在 `deleted: true` 的条目且索引与之同步
- **THEN** `entries` 检查的活跃条目数 SHALL 不含该条目
- **AND** `index` 检查 SHALL 为 `OK`，不得提示「与文件数不一致」或要求 `rebuild`

#### Scenario: 索引真的缺少条目时仍然报警

- **WHEN** 索引行数与活跃文件数不一致（真实漂移）
- **THEN** `index` 检查 SHALL 保持 `WARN` 并提示 `rebuild`
