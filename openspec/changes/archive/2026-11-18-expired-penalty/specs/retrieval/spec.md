# retrieval Specification Delta

## ADDED Requirements

### Requirement: 过期条目可配降权

有 invalid_at 的过期条目 SHALL 不硬排除，而是以可配 penalty 降权参与检索排序。superseded_by 与 invalid_at 共存时，penalty 叠加。

#### Scenario: 过期条目降权但可见

- **WHEN** 检索命中一条有 invalid_at 的过期条目
- **THEN** 该条目 SHALL 以 expired_penalty（默认 0.1）乘入 score，NOT 被硬排除
- **AND** 过期条目不再叠加 recency 衰减（通过 penalty 已表达时效终结）

#### Scenario: 过期与取代叠加

- **WHEN** 检索命中一条同时有 superseded_by 和 invalid_at 的条目
- **THEN** 该条目的 penalty SHALL 等于 supersede_penalty × expired_penalty 的乘积
- **AND** supersede_penalty 默认 0.5、expired_penalty 默认 0.1，乘积默认 0.05

#### Scenario: --as-of 历史查询不受影响

- **WHEN** 用户以 --as-of 参数查询历史时刻
- **THEN** as_of_date 落在 valid_from 至 invalid_at 区间内时 SHALL 召回且 score 不含 penalty
- **AND** as_of_date 在区间外时 SHALL 不返回该条目