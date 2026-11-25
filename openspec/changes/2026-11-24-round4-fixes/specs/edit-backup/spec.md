# Edit-mode spec — 备份含正文与存档留档

## MODIFIED Requirements

### Requirement: 备份内容完整（变更：备份须含正文）
编辑备份文件 `<id>--<timestamp>.bak.json` SHALL 在完整 frontmatter（平铺）之外携带正文（键名 `body`）。只含 frontmatter 的旧备份 SHALL 仍可读取。回退时 SHALL 整版还原（frontmatter + 正文）；旧备份无正文时正文沿用当前内容。

#### Scenario: 修改结论后备份保留旧结论
- **GIVEN** 一条记忆正文结论为「旧结论甲」
- **WHEN** 用户进入编辑、`set conclusion 新结论乙`、`save`
- **THEN** 正文结论为「新结论乙」，且 initial 备份文件中出现「旧结论甲」

#### Scenario: 回退整版还原
- **GIVEN** 某条目有一份含正文的备份
- **WHEN** 用户执行 rollback
- **THEN** frontmatter 与正文都回到备份时刻

### Requirement: 编辑存档留档（变更：final snapshot 必须产生）
编辑模式下 `save` SHALL 写入最终版本 **并**留一条 final snapshot；进入编辑与存档各产生一条备份（共 2 条）。`set boost` SHALL 按数值归一化写回：输入 `3` 落 `3`，越界钳制到 [0, 10]，非数值 SHALL 提示且不落盘。

#### Scenario: 存档两条备份
- **GIVEN** 一条无备份的记忆
- **WHEN** 用户 `edit` 后 `set boost 3` 再 `save`
- **THEN** frontmatter 的 boost 为 `3`，备份数为 2

## ADDED Requirements

### Requirement: 暂存蒸馏的溯源字段完整
`batch-distill --json-output`（只产候选、不入库）写溯源记录时 SHALL 填充模型名、温度、审批人、审批结论、关联记忆标识；审批相关字段 SHALL 标记为待审批状态（`pending`）而非留空。

#### Scenario: 暂存候选的 trace 可追溯
- **WHEN** 用户用 `--json-output` 产出一批候选
- **THEN** trace 表最新一条记录的 `llm_temperature`、`approved_by`、`approval_decision` 均非空
