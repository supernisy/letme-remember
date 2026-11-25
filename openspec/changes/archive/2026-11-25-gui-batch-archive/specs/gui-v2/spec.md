## ADDED Requirements

### Requirement: 记忆浏览页批量归档与结果汇总

记忆浏览页 SHALL 允许把已选条目一次性归档，归档前必须经用户确认，归档后必须给出可追溯的结果汇总。归档是唯一写操作，本能力 MUST NOT 提供删除或物理清理入口。

#### Scenario: 有选中才出现批量操作入口

- **WHEN** 已选条目数大于 0
- **THEN** 工具栏 SHALL 出现「执行批量操作」按钮
- **WHEN** 已选条目数为 0
- **THEN** 该按钮 MUST NOT 出现

#### Scenario: 执行前必须确认

- **WHEN** 用户点击「执行批量操作」
- **THEN** MUST NOT 立即发起归档请求，SHALL 先呈现确认区
- **AND** 确认区 SHALL 写明将归档的条目数量、归档后这些条目不再出现在默认检索、操作前会自动打快照
- **AND** 确认区 SHALL 列出全部待归档条目的名称，而不只是数量
- **AND** 用户取消时 MUST NOT 发出任何请求

#### Scenario: 只提交选中条目且不可重复提交

- **WHEN** 用户确认归档
- **THEN** 请求体 SHALL 只包含当前选中集合的 id，MUST NOT 包含整页条目
- **AND** 请求进行中按钮 SHALL 置灰并显示执行中，重复点击 MUST NOT 发出第二次请求

#### Scenario: 结果汇总可追溯

- **WHEN** 归档请求返回
- **THEN** 页面 SHALL 显示成功条数与失败条数
- **AND** 有失败时 SHALL 逐条列出失败条目的 id 与原因
- **AND** SHALL 显示快照文件路径，供用户自行恢复
- **AND** 全部成功时 SHALL 刷新列表并把成功条目移出已选集合；有失败时失败条目 SHALL 保持选中

#### Scenario: 归档后从默认列表消失

- **WHEN** 归档成功且列表已刷新
- **THEN** 已归档条目 MUST NOT 再出现在默认列表，对应文件 SHALL 位于数据目录的 `archive/` 下
