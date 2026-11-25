## 1. 选择状态

- [x] 1.1 `BrowseView.vue` 用响应式 `Set<string>` 保存已选 id，提供 `toggle` / `selectPage` / `clearSelection`
- [x] 1.2 每个条目渲染复选框，可访问名称为「选择 记忆：<名称>」，勾选不触发打开详情
- [x] 1.3 工具栏「全选本页」「取消全选」作用于当前页；无选中时取消全选禁用

## 2. 计数与保留

- [x] 2.1 工具栏右侧显示「已选中 N 条」，N 为 0 时隐藏
- [x] 2.2 翻页、改搜索词、改类型过滤、切「只看被取代」均不清空已选集合

## 3. 样式

- [x] 3.1 复选框所在行与条目按钮同行布局，窄屏不溢出
- [x] 3.2 只用 `tokens.css` 语义变量，不写死颜色

## 4. 验证与归档

- [x] 4.1 `scripts/verify_multi_select.mjs`：临时目录造 21 条，用 Playwright 断言复选框数量、勾选计数、全选本页、翻页保留、改过滤保留
- [x] 4.2 `npx vite build` 无 TS 报错，`gui/dist/` 更新
- [x] 4.3 `openspec validate --specs --strict` 通过后归档
