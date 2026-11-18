# retrieval

## Purpose

定义记忆的检索能力：三层路径（常驻索引、关键词、语义）、排序公式，以及「读路径零 LLM 调用」的核心原则。

## Requirements

### Requirement: 三层检索路径

检索 SHALL 提供三条路径，按确定性从高到低排列。

#### Scenario: 检索路径分层
- **WHEN** 系统需要检索记忆
- **THEN** 依次可用：
  - 路径一：常驻索引注入（确定性，不调模型）
  - 路径二：关键词检索（BM25 / FTS5）
  - 路径三：语义检索（向量，v1.1 加入）

### Requirement: 读路径零 LLM 调用

检索过程 SHALL 不消耗大模型 token。

#### Scenario: 检索不调模型
- **WHEN** 用户检索「某条记忆」
- **THEN** 检索路径 MUST NOT 调用任何大模型
- **AND** 纯本地关键词/向量计算完成，零网络、零 token

### Requirement: 排序公式

检索结果 SHALL 按「相关度 × 排序乘数 × 新鲜度」排序。

#### Scenario: 排序计算
- **WHEN** 返回多条候选记忆
- **THEN** 按 relevance（相关度）× boost（排序乘数）× recency（新鲜度）计算最终分数并排序

### Requirement: 时间衰减与兜底

新鲜度 SHALL 采用指数衰减 + 半衰期，并有下限兜底，旧的记忆沉底但不会被彻底遗忘。

#### Scenario: 旧记忆沉底而非消失
- **WHEN** 一条记忆随时间变旧
- **THEN** 其新鲜度按指数衰减（每过半衰期减半）
- **AND** 有下限兜底（recency floor），新鲜度不会降到 0

### Requirement: 关键词与语义混合可插拔

关键词检索与向量语义检索 SHALL 可插拔组合。

#### Scenario: 向量开关
- **WHEN** 向量能力未接入（v1）
- **THEN** 仅使用关键词检索，向量检索关闭
- **AND** 未来接入向量后，两者用融合算法（如 RRF）合并排名

### Requirement: 语义检索常驻化与故障隔离

语义检索 SHALL 通过常驻服务提供：向量模型只加载一次、常驻内存，检索请求毫秒级返回；服务不可用时 SHALL 自动降级为纯关键词检索，SHALL NOT 使主流程卡死或超时。

#### Scenario: 常驻服务毫秒级召回

- **WHEN** 常驻服务已就绪，客户端发起语义召回
- **THEN** 系统 SHALL 在秒级内返回带语义分数与关键词分数的融合结果

#### Scenario: 服务离线降级关键词

- **WHEN** 常驻服务未启动、超时或异常
- **THEN** 系统 SHALL 自动降级为纯关键词检索（禁用向量），在宿主超时上限内返回结果
- **AND** SHALL NOT 报错中断，检索结果仍可用

#### Scenario: 模型离线加载

- **WHEN** 常驻服务启动加载向量模型
- **THEN** 系统 SHALL 离线加载本地缓存模型（禁联网验证），避免联网重试拖慢启动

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
