## 1. keep_score → boost 基准映射

- [x] 1.1 在 `lmr/config.py` 加 `keep_score_map`（{1:0.2,2:0.5,3:1.0,4:2.0,5:3.0}）+ `keep_score_to_boost()` 映射函数，verify：映射单调递增、可覆盖
- [x] 1.2 在 `lmr/store.py` `build_candidate` 接 keep_score：有 keep_score 且无显式 boost 时映射为 boost 基准，verify：distill 候选带 keep_score 落库后 boost 正确
- [x] 1.3 在 `lmr/distill.py` `_filter_by_keep_score` 不再 pop keep_score（保留流入 build_candidate），截断逻辑（<3 丢弃）保留，verify：候选不再丢失 keep_score

## 2. 检索回馈 + 新鲜度联动

- [x] 2.1 在 `lmr/config.py` 加 `access_gain`（默认 0.2）、`importance_link`（默认 0.5）、`boost_norm`（默认 1.0）配置项
- [x] 2.2 在 `lmr/index.py` recall 接入访问回馈：`boost_effective = boost_base × (1 + access_gain × log(1+count))`，verify：命中越多次 boost 上浮越多、count=0 不上调
- [x] 2.3 在 `lmr/index.py` `_recency` 接新鲜度联动：有效半衰期随 boost 拉伸，verify：boost 高衰减慢、floor 仍生效

## 3. 测试与回归

- [x] 3.1 补 keep_score 映射、访问回馈、新鲜度联动的单元/集成测试，verify：`python -m pytest -q` 通过
- [x] 3.2 跑 OpenSpec validate，verify：change 校验通过
- [x] 3.3 归档 change（应用 spec delta 到主 specs）
