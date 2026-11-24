# Retrieval spec — 方向①

## MODIFIED Requirements

### Requirement: applicability 维度加权
检索排序 SHALL 根据 applicability 四槽（audience/scenario）与查询词的匹配上浮分数。每条记忆的检索分 SHALL 乘 `app_bonus` 因子，即 for matching column in (app_audience, app_scenario): if column value in query: bonus += (column_bonus - 1.0)。默认 app_audience_bonus=1.15，app_scenario_bonus=1.10。

#### Scenario: 查询命中 applicability 维度
- **GIVEN** 一条记忆的 app_audience="面试官"
- **WHEN** 用户查询包含"面试"一词
- **THEN** 该记忆的检索分数上浮 15%（app_bonus=1.0+0.15=1.15）