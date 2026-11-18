# gui-v2 Specification Delta

## ADDED Requirements

### Requirement: 配置参数面板

GUI SHALL 提供「系统设置」页面，以中文标签展示 10 项可调参数，每项支持 slider 或数字输入。修改参数后 SHALL 实时 mock preview 检索效果，确认后保存。

#### Scenario: 参数面板展示

- **WHEN** 用户打开「系统设置」页面
- **THEN** SHALL 展示 10 项参数：注入预算上限、最大召回数、新鲜度半衰期、被取代降权系数、过期降权系数、语义关键词混合比、访问热度增益、重要度联动强度、启用大模型蒸馏开关、模型选择
- **AND** 每项参数旁显示当前生效值

#### Scenario: mock 即时预览

- **WHEN** 用户拖动任意参数滑块
- **THEN** 系统 SHALL 在 300ms debounce 后用临时参数值跑 recall（不落盘）
- **AND** 右侧面板显示 Top-5 检索结果 + 每条的分值分解（匹配度 × 排序乘数 × 新鲜度 × 惩罚因子）
- **AND** 快捷查询词列表从 access 表取最近 30 天高频 Top-10，用户可多选
- **AND** 用户可自行输入自定义查询词

#### Scenario: 保存生效

- **WHEN** 用户点击「保存」
- **THEN** 系统 SHALL 将当前参数值写入 config.json
- **AND** 后续检索立即使用新参数

### Requirement: 编辑模式界面

GUI SHALL 对每条记忆提供「进入编辑」入口。进入编辑模式后展示记忆的完整字段编辑器，编辑过程中实时预览检索效果，退出时存档。

#### Scenario: 编辑模式进入与退出

- **WHEN** 用户点击一条记忆的「编辑」按钮
- **THEN** 系统 SHALL 自动保存 initial snapshot 并进入编辑界面
- **WHEN** 用户点击「保存并退出」
- **THEN** 系统 SHALL 写入最终版本并留档 final snapshot
- **AND** 若用户点击「放弃」，系统 SHALL 不存档且丢弃所有未保存修改

#### Scenario: boost 实时预览

- **WHEN** 用户在编辑模式中拖动 boost 滑块
- **THEN** 右侧面板 SHALL 实时显示该记忆在当前参数值下的 Top-5 检索排名变化
- **AND** 排位变化用颜色标注（上升=红，下降=绿）

### Requirement: 批量运维界面

GUI SHALL 支持跨页面选中多条记忆，执行批量归档、批量解归档、批量改类型、健康扫描。操作前自动 snapshot，支持回退。

#### Scenario: 跨页面多选

- **WHEN** 用户在记忆浏览页面选中多条记忆
- **THEN** 选中状态 SHALL 保留在前端内存中，切换分页不清空
- **AND** 页面上方显示已选中数量与「执行批量操作」按钮

#### Scenario: 批量操作执行

- **WHEN** 用户执行批量归档
- **THEN** 系统 SHALL 在操作前自动 snapshot tar，逐条归档，逐条报 stderr 错误
- **AND** 操作完成后展示成功 N 条 / 失败 M 条的结果概要
- **AND** snapshot 保留规则：最近 3 次 + 30 天内，双重过滤