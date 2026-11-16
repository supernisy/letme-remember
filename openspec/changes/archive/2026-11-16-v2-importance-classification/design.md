## Context

方向③「重要度分类法」经方案讨论稿收敛为「类别定基准 + 使用定浮沉 + 锚点防全打 6 分」。用户已拍板核心路径：**复用 `keep_score`（1~5）**，而非新增字段、也非按 CoALA 三类定基准（三类粒度太粗）。

现状：
- `distill.py` `_filter_by_keep_score` 把 `keep_score` 用于截断（<3 丢弃）后 `pop` 掉，不落库。
- `store.py` `build_candidate` 里 `boost` 默认 `1.0`，只从 `raw.get("boost")` 取，不认识 `keep_score`。
- `index.py` 检索公式 `score = fused × boost × recency × supersede_penalty`，`_recency` 半衰期固定 `recency_half_life_days`，无访问回馈。
- `access` 表已有 count/last_at。

## Goals / Non-Goals

**Goals:**

- `keep_score`（1~5）落库为 boost 基准（确定性映射，不靠模型再猜）。
- 检索回馈：`access.count` 让「被反复用到的记忆」boost 缓慢上浮。
- 重要度↔新鲜度联动：boost 高 → recency 半衰期长。
- 0 分档：keep_score=1 映射为最低 boost（可存、可精确查、不占泛召回预算）。

**Non-Goals:**

- 不新增 importance 字段。
- 不做纯 LLM 打分（锚点已在 prompt，类别法为主）。
- 不改 type 语义、不改 supersede_penalty 逻辑。

## Decisions

### 决策 1：keep_score → boost 用确定性映射，而非 LLM 再打分

**为什么**：`keep_score` 已经是 LLM 在蒸馏时给的分（带锚点），再在入库时让 LLM 打一次是重复且会漂移。确定性映射把「模型直觉」收敛成「代码可预期」。

**做法**：`keep_score` 1~5 → boost 基准，映射表写死在 `config.py`（可覆盖）：
`{1: 0.2, 2: 0.5, 3: 1.0, 4: 2.0, 5: 3.0}`。映射函数 `keep_score_to_boost()` 放 `store.py` 或 `config.py`。

### 决策 2：检索回馈用「乘法上浮 + 对数压缩」，防止刷爆

**为什么**：纯线性 `count × 系数` 会被高频条目刷到无意义的大值。对数压缩让「第 1 次到第 2 次」的增益最大、之后边际递减——符合「被用到几次就该浮上来，但不会无限浮」。

**做法**：`boost_effective = boost_base × (1 + access_gain × log(1 + count))`，`access_gain` 默认 0.2（可配）。`count=0` 时 `log(1)=0`，不额外上调，存量无访问记录不受影响。

### 决策 3：新鲜度联动用「半衰期随 boost 拉伸」

**为什么**：FadeMem 的做法——重要度越高、半衰期越长。直接改 `_recency` 的 half_life，让 boost 高的条目衰减更慢。

**做法**：`effective_half_life = recency_half_life_days × (1 + importance_link × (boost_effective / boost_norm - 1))`，`importance_link` 默认 0.5（可配，0=关闭联动），`boost_norm` 默认 1.0。用 `boost_effective`（已含回馈）而非 `boost_base`，让「被用到的记忆」也衰减更慢。

### 决策 4：0 分档 = keep_score 1 映射最低 boost，不做特殊分支

**为什么**：`keep_score=1` 已被 DISTILL_PROMPT 定义为「边缘可弃」，映射到最低 boost（0.2）即达成「可精确查、不占泛召回预算」——不需要单独的 `0` 档位和特殊逻辑。

**做法**：映射表里 `1 → 0.2` 即可；`keep_score < 3` 仍被截断（现有 KEEP_SCORE_MIN=3），所以实际落库的最低是 3→1.0，1/2 只对「未来放宽阈值」预留语义。

## Risks / Trade-offs

- **回馈上调的幅度未标定** → `access_gain`、`importance_link` 都留 config 可调，后期用 access 指标定。
- **keep_score 映射的 boost 值未标定** → 映射表在 config 可覆盖，先用保守默认。
- **存量条目无 keep_score** → 存量 boost 已落库（默认 1.0），回馈从 access 表现有 count 起步，不需要回填 keep_score。
