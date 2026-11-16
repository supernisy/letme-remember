## ADDED Requirements

### Requirement: boost 的来源语义

`boost`（排序乘数，0~10）SHALL 承载「入库后重要度」：蒸馏时模型给的 keep_score 落库为 boost 基准，用户仍可显式覆盖，检索回馈在其上动态上调。`importance` 仍保持「入库前筛选阀」语义，不单独落库。

#### Scenario: boost 与 importance 分工

- **WHEN** 一条记忆从蒸馏到落库
- **THEN** keep_score（入库前筛选阀）SHALL 映射为 boost 基准（入库后排序乘数）落库
- **AND** importance SHALL 仍是入库前的一次性筛选阀，不新增独立落库字段

#### Scenario: 用户可覆盖基准

- **WHEN** 用户显式指定 boost
- **THEN** 用户指定的值 SHALL 覆盖 keep_score 映射出的基准
- **AND** boost 范围 SHALL 仍受 boost_min / boost_max 约束
