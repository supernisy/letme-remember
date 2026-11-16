## ADDED Requirements

### Requirement: 排序乘数的动态来源

`boost`（排序乘数）SHALL 不再仅是用户手动填写的静态值，而是由「keep_score 基准 + 访问回馈」动态决定：蒸馏时的 keep_score（1~5）落库为 boost 基准，检索命中次数（access.count）让被反复用到的记忆缓慢上浮。

#### Scenario: keep_score 落库为 boost 基准

- **WHEN** 蒸馏产出候选记忆并带 keep_score（1~5）
- **THEN** 系统 SHALL 把 keep_score 通过确定性映射转为 boost 基准值落库（而非丢弃）
- **AND** 映射表 SHALL 可在配置里覆盖，默认从低到高单调递增

#### Scenario: 访问回馈上调

- **WHEN** 一条记忆被检索命中累计 N 次（access.count）
- **THEN** 其有效 boost SHALL 随命中次数缓慢上浮（对数压缩，边际递减）
- **AND** 从未被命中的记忆（count=0）SHALL 不上调

#### Scenario: 检索不调模型

- **WHEN** 计算 boost 基准映射与访问回馈
- **THEN** 整个过程 SHALL 是纯确定性计算，MUST NOT 调用大模型

### Requirement: 重要度与新鲜度联动

新鲜度衰减的半衰期 SHALL 随记忆的排序乘数（boost）联动：boost 越高的记忆，半衰期越长、衰减越慢，避免「重要记忆被新鲜度淹没」。

#### Scenario: 高权重记忆衰减更慢

- **WHEN** 两条记忆新鲜度计算，其中一条 boost 更高
- **THEN** boost 更高的那条 SHALL 使用更长的有效半衰期，衰减更慢
- **AND** 联动强度 SHALL 可配置（可设为 0 关闭联动，回到固定半衰期）

#### Scenario: 兜底仍生效

- **WHEN** 联动后仍计算新鲜度
- **THEN** 新鲜度下限（recency floor）SHALL 仍然生效，不会因联动而降到 0 以下
