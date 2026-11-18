# Proposal: invalid_at 从硬排除改为可配 penalty

## Why

当前 `invalid_at` 有值的条目在默认检索中被硬排除（完全不可见）。但「喜欢过西瓜」这类已过期的历史偏好本身仍有信息价值。同一个 `invalid_at` 字段承载了「事实不再成立」和「事件窗口关闭」两种不同语义，一刀切硬排除会丢信息。

## What Changes

| 项 | 当前 | 改为 |
|---|---|---|
| invalid_at 条目默认检索 | 硬排除（continue） | expired_penalty × 0.1x 降权，仍可被检索 |
| superseded_by + invalid_at 共存 | 未定义 | 叠加：supersede_penalty × expired_penalty = 0.05x |
| --as-of 历史查询 | invalid_at 条目硬排除 | 不变（as_of 在有效窗口内 → 正常召回；窗口外 → 不返回） |
| 新增配置项 | 无 | expired_penalty（默认 0.1） |

## Capabilities

- **Governance** (修改): 失效不删除但降权替代硬排除
- **Retrieval** (修改): 过期条目 penalty 参与排序融合

## Impact

- 改 `lmr/index.py` recall 过滤逻辑
- 改 `lmr/config.py` DEFAULT_SETTINGS 加 expired_penalty
- 不改 CLI 参数（不追加 --include-expired 开关）
- 不改 --as-of 行为