# Design: invalid_at 从硬排除改为可配 penalty

## Context

当前 `lmr/index.py` recall 中 `invalid_at` 条目走 `continue` 硬排除。Zep/Graphiti 的双时态模型和 MemoryBank/PRA 的衰减模型一致表明：失效是状态标记而非删除理由。

## Goals

- invalid_at 条目从硬排除改为 expired_penalty 降权
- superseded_by + invalid_at 共存时叠加
- --as-of 行为不变
- 新增可配配置项 expired_penalty（默认 0.1）

## Decisions

### D1: penalty 计算位置

在现有 `_recency` 和 `supersede_penalty` 之间插入 `expired_penalty`：

```
score = fused × boost × recency × supersede_penalty × expired_penalty
         (expired 时不跑 recency，直接 × 0.1)
```

过期的条目不叠加 recency 衰减——因为 `expired_penalty × 0.1` 已表达「时效终结」，再叠 recency 会把失效时间很早的条目压到几乎不可见的 0.001x 级别。

### D2: 与 superseded_by 的叠加

```python
penalty = 1.0
if row["superseded_by"]:
    penalty *= float(settings.get("supersede_penalty", 0.5))
if row["invalid_at"]:
    penalty *= float(settings.get("expired_penalty", 0.1))
# 两者共存：0.5 × 0.1 = 0.05x
```

### D3: archived 仍硬排除

归档（`archived=1`）是用户主动移出检索——不算「不想要但还有用」，算「决定不要了」，保持硬排除。

## Risks

- 现有 739 条记忆中有多少条有 invalid_at？如果旧数据大量带 invalid_at，改为降权后检索结果底部会出现长期不活跃的条目。这是可接受的行为变化——用户一眼能看到截断标注。
- 但是性能影响：如果 expired 条目占比超过 20%，检索基数增大。需要在 recall 的 limit 截断处确保不因更多候选而多耗资源（limit 在 penalty 前还是后？——应该在 penalty 前，因为 penalty 只影响排序、不影响候选池大小）。