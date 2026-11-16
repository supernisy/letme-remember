## Why

入库后的检索排序权重 `boost`（0~10）目前是**用户手动指定、默认 1.0**——没有「从内容自动判断这条记忆该多重要」的系统分类。方向③要补上这块：让「重要度」从「模型/用户猜」变成「类别定基准 + 使用定浮沉」。

关键认知（业界 AI Memory Works 结论）：重要度衡量的不是「这条多有趣」，而是「这条还值得被召回到什么时候」——把它从哲学问题变成工程问题，才能稳定打分、不「全打 6 分」。

现有条件已经铺好路：
- `distill.py` 已有 `keep_score`（1~5），但**只做入库前截断（<3 丢弃）、用完即弃**，没落库。
- `access` 表（`index.py`）已记录 recall 命中次数（count + last_at），「检索回馈」的数据源已具备。
- 检索公式 `score = fused × boost × recency × supersede_penalty` 已成型。

缺口就是：把 `keep_score` 接进 `boost`，再把 `access.count` 接进「被真用到的记忆往上浮」，并把「重要度↔新鲜度」联动起来。

## What Changes

- `keep_score`（1~5）从「入库前丢弃」改为「落库为 boost 基准」：映射成 boost（如 1→0.2、3→1.0、5→3.0），不再用完即弃。
- 检索回馈上调：`access.count` 命中次数 → boost 缓慢上浮（`boost_effective = boost_base × (1 + access_gain)`），让「被反复用到的记忆自己往上浮」。
- 重要度↔新鲜度联动：boost 越高的记忆，recency 半衰期越长（衰减越慢），避免「重要记忆被新鲜度淹没」。
- 0 分档：`keep_score=1`（边缘可弃）映射为最低 boost（≈0.2），仍可精确查、但不占泛召回预算。

## Capabilities

### Modified Capabilities

- `memory-model` / `retrieval`: 检索排序的 boost 从「静态手填」升级为「keep_score 基准 + 访问回馈动态上调」，recency 半衰期随 boost 联动。

## Impact

- 代码：`lmr/distill.py`（keep_score 不再 pop）、`lmr/store.py`（build_candidate 接 keep_score 映射 boost）、`lmr/index.py`（recall 接入访问回馈 + recency 联动）、`lmr/config.py`（新增可配置项）。
- 数据：无迁移（存量 boost 已落库，新写入才带 keep_score 映射；存量条目回馈从 access 表现有 count 起步）。
- 依赖：无新增外部依赖。

## Non-goals

- 不新增独立 importance 字段（复用既有 keep_score → boost，避免字段膨胀、不违背「importance 不单独落库」的既有理念）。
- 不做纯 LLM 打分（类别法 + 行为信号为主，锚点已在 DISTILL_PROMPT 里）。
- 不改 CoALA 三类 type 的语义。
