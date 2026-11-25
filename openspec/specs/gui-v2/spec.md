# gui-v2

## Purpose

定义 letme-remember 记忆控制台 GUI 的 v2 重构需求：从单文件只读原型升级为 Vite + Vue 3 + Ant Design Vue 的可编译工程，并补足无障碍、响应式、主题一致性。GUI 是记忆仓库的「结论优先观察窗」，当前阶段只读、写/编辑口子预留，供后续开放。

## Requirements

### Requirement: 工程化与技术栈

GUI SHALL 从单文件 HTML 原型重构为 Vite + Vue 3 + TypeScript + Ant Design Vue 的可编译工程，位于 `gui/` 目录，构建产出 `gui/dist/` 静态文件。

#### Scenario: 可编译构建
- **WHEN** 在 `gui/` 目录执行构建命令
- **THEN** 产出 `dist/index.html` 及静态资源
- **AND** 构建产物无需后端即可被静态服务器 serve

#### Scenario: 后端服务静态目录
- **WHEN** 用户通过 `python mem.py gui` 启动
- **THEN** 后端 SHALL serve `gui/dist/` 目录下的静态文件
- **AND** 保留全部 6 个只读 JSON API 不变

### Requirement: 四个视图完整迁移

GUI SHALL 保留四个视图：总览、系统状态、记忆浏览、记忆体检，功能与原原型一致。

#### Scenario: 总览视图
- **WHEN** 用户打开 GUI 首页
- **THEN** 显示一句话健康判定、类型分布、数据状态、来源分布
- **AND** 数据来自 `/api/overview` 接口

#### Scenario: 系统状态视图
- **WHEN** 用户切换到系统状态
- **THEN** 显示向量库、embedding、常驻服务的运行状态
- **AND** 数据来自 `/api/status` 接口

#### Scenario: 记忆浏览视图
- **WHEN** 用户切换到记忆浏览
- **THEN** 支持关键词搜索、类型过滤、被取代过滤、分页
- **AND** 数据来自 `/api/memories` 接口

#### Scenario: 记忆体检视图
- **WHEN** 用户切换到记忆体检
- **THEN** 显示逐条记忆的健康诊断（冲突/过期/缺来源）
- **AND** 数据来自 `/api/health` 接口

### Requirement: 主题一致性

GUI SHALL 使用浅色主题，与用户 IDE 的 light 主题一致，不再使用深色背景。

#### Scenario: 浅色主题
- **WHEN** 页面加载
- **THEN** 背景为浅色、正文为深色文字
- **AND** 语义色（涨红跌绿等）在浅色底上保持可读

### Requirement: 无障碍

GUI SHALL 满足 WCAG 2.2 AA 基线：键盘路径、可见焦点、语义结构、对比度。

#### Scenario: 键盘与焦点
- **WHEN** 用户使用键盘 Tab 导航
- **THEN** 所有交互元素 SHALL 可聚焦且有可见焦点样式
- **AND** 不依赖鼠标即可完成主要操作

#### Scenario: 对比度与动效
- **WHEN** 文本与背景呈现
- **THEN** 正文对比度 SHALL 达到 4.5:1
- **AND** 系统偏好减少动效时 SHALL 降级动画

### Requirement: 响应式布局

GUI SHALL 在窄屏（手机/窄窗）下可用，不因固定宽度溢出。

#### Scenario: 窄屏重排
- **WHEN** 视口宽度缩小到 320px
- **THEN** 布局 SHALL 重排为单列，不产生横向滚动
- **AND** 侧边导航折叠为可触达的入口

### Requirement: 概念字段对齐

GUI SHALL 使用改名后的概念字段：排序乘数用 `boost`，不再使用 `weight`；审批/筛选阀用 `gate_level`/`keep_score`，不再使用 `importance`。

#### Scenario: 排序乘数展示
- **WHEN** 记忆卡片展示排序信息
- **THEN** 显示 `boost` 字段值，不显示 `weight`
- **AND** 不存在 `weight`/`importance` 字段引用

### Requirement: 写操作口子预留

GUI SHALL 明确标注「当前只读」，并为后续写/编辑操作预留口子，不将只读表述为永久状态。

#### Scenario: 只读文案
- **WHEN** 页面呈现只读状态
- **THEN** 文案 SHALL 表述为「当前只读 / 写·编辑待开放」
- **AND** 不出现「永久只读」或「写操作未开放」这类终态表述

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

### Requirement: 记忆浏览页多选状态

记忆浏览页 SHALL 支持对列表条目多选，并把选择结果保存在前端内存中跨页、跨过滤条件保留。选择状态仅存在于前端，本能力的任何操作 MUST NOT 触发写请求。

#### Scenario: 每行出现复选框

- **WHEN** 记忆浏览页加载出列表条目
- **THEN** 每个条目 SHALL 渲染一个复选框
- **AND** 复选框的可访问名称 SHALL 形如「选择 记忆：<条目名称>」，名称缺失时用条目 id 代替

#### Scenario: 勾选后显示已选数量

- **WHEN** 用户勾选若干条目
- **THEN** 工具栏 SHALL 显示「已选中 N 条」，N 为当前选择集合的元素个数
- **AND** N 为 0 时 MUST NOT 显示该数量标签

#### Scenario: 全选本页与取消全选

- **WHEN** 用户点击「全选本页」
- **THEN** 当前页全部条目的复选框 SHALL 变为选中，且 N 增加对应条数
- **WHEN** 用户点击「取消全选」
- **THEN** 当前选择集合 SHALL 清空，N 归零

#### Scenario: 翻页后选择保留

- **WHEN** 用户在当前页选中若干条目后翻到另一页
- **THEN** 已选集合 SHALL 保持不变，N 不回退也不清零

#### Scenario: 更改过滤条件后选择保留

- **WHEN** 用户修改搜索词、类型过滤或「只看被取代」勾选
- **THEN** 已选集合 SHALL 保持不变
- **AND** 列表按新条件重新加载，新列表中仍选中的条目复选框 SHALL 呈选中态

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
