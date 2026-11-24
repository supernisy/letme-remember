# SLO指标看板 + 蒸馏溯源

## 背景

observability spec 定义了健康四维、分级待办、三层下钻等信息架构，但后端缺少对应的指标计算端点，前端缺少可视化页面。

## 变更摘要

1. **SLO 四维指标**：GET /api/slo 从 access/memories/trace 表计算覆盖率/新鲜度/查询负载/蒸馏成功率
2. **蒸馏溯源**：GET /api/trace 暴露近期蒸馏记录 + 热门查询 Top-N
3. **前端页面**：SLOView.vue（四指标卡片 + P0-P3 分级告警）、TraceView.vue（蒸馏时间线）

## 影响范围

- 后端 gui_server + 前端 2 新页面 + 路由 + API 封装