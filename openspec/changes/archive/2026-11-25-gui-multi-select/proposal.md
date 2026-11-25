## Why

记忆浏览页只能单条点开查看，无法表达「这几条一起处理」的意图。后续要上批量归档，但后端 `POST /api/batch/archive` 已经就绪、前端却连「选中」这个状态都没有。

因此先只做选择状态这一层：它不写任何数据、无副作用，可以独立验证；确认稳定后再接批量操作。

## What Changes

- 记忆浏览页每行左侧新增复选框，`aria-label` 形如「选择 记忆：<名称>」。
- 工具栏新增「全选本页 / 取消全选」，作用于当前页已加载条目。
- 有选中时工具栏右侧显示「已选中 N 条」，N 为跨页累计。
- 已选集合保存在前端内存（`Set<id>`），翻页、改搜索词、改类型过滤、切「只看被取代」均保留，不清空。
- 选中数量为 0 时不显示数量标签；不出现任何批量执行按钮（属后续变更）。

## Capabilities

### New Capabilities

（无）

### Modified Capabilities

- `gui-v2`: 记忆浏览页从「只能单条只读浏览」扩展为「支持多选并维持跨页选择状态」，新增一条关于选择状态的 requirement。

## Impact

- 代码：仅 `gui/src/views/BrowseView.vue`（必要样式就地新增，沿用 `tokens.css` 语义变量）；不改后端、CLI、索引、备份模块。
- 数据：无。本变更不发起任何写请求，不触碰 `store/`、`archive/`、`index.db`。
- 构建：`gui/dist/` 需重新构建，后端优先读取该目录。
- 测试：新增 `scripts/verify_multi_select.mjs`，用 Playwright 对临时数据目录做断言。
