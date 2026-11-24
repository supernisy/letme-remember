# Observability spec — SLO+trace

## ADDED Requirements

### Requirement: SLO 四维指标 API
系统 SHALL 提供 GET /api/slo 端点，返回覆盖率（有来源链的条目占比）、新鲜度（近 90 天更新的条目占比）、查询负载（近 7 天被访问的记忆数）、蒸馏成功率（trace 中已关联记忆的记录占比）四个指标，缺数据源的指标 SHALL 返回 null 而非假值。

#### Scenario: 正常查询
- **WHEN** 客户端请求 /api/slo
- **THEN** 返回 JSON 含 coverage/freshness/recent_access/distill_success_rate 四个数值

### Requirement: 蒸馏溯源 API
系统 SHALL 提供 GET /api/trace?limit=N&days=D 端点，返回近期蒸馏记录列表（含源文件、分块位置、模型信息、关联记忆 ID）和热门查询 Top-N。

#### Scenario: 查看最近 20 条蒸馏记录
- **WHEN** 客户端请求 /api/trace?limit=20
- **THEN** 返回 recent 数组含 20 条 trace 记录，top_queries 含热门查询词

### Requirement: SLO 前端看板
前端 SHALL 以四张指标卡片展示 SLO 数据，卡片边框 SHALL 按 ok/warn/crit 三色区分健康状态，下方 SHALL 展示 P0-P3 分级告警。

### Requirement: 蒸馏溯源前端时间线
前端 SHALL 展示蒸馏记录时间线，每条含源文件、分块位置、模型、温度参数和入记忆 ID。