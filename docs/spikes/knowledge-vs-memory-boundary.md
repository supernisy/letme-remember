# 知识 vs 记忆：边界定义与四层模型

> 读者：自己（未来做 2.0+ 需求时回查）｜用途：设计依据与待研课题的讨论记录
> 日期：2026-11-18｜触发：方向⑥结束后的项目回顾讨论
> 业界参考：Sumers et al. (TMLR 2024) CoALA；The Missing Knowledge Layer (arXiv 2604.11364, 2026-04)

---

## 0. 这个 spike 在回答什么问题

我们项目的 semantic 类型（338 条 / 739，46%）存的内容长得像「知识」——抽象结论、规律、判断。那它到底该算记忆、还是该算知识？两者边界在哪？如果是知识，为什么不做成独立的知识库而非要塞进记忆系统？

以下是从业界文献中确认的答案。

---

## 1. 结论摘要（如果只看一段）

**记忆和知识的边界不在「内容形态」，在「更新机制」。**

- **Knowledge**（知识）更新靠**取代（supersession）**：新事实不使旧事实变假，两者都保留并链接，旧事实只是被标记为「已被改进」。
- **Memory**（记忆）更新靠**遗忘（decay）**：自然衰减，除非跨会话巩固。
- **Wisdom**（智慧）更新靠**证据门槛修订（evidence-gated revision）**：同一条经验在不同会话中反复验证、累积证据达标后才晋升。

我们项目的 semantic 类型，实际上是 Knowledge + Wisdom 的合并简化版。论文明确说这种合并是 viable 的，代价是两种不同的更新机制挤进同一套逻辑。

---

## 2. 四层模型（The Missing Knowledge Layer, arXiv 2604.11364）

CoALA（2024）的三类记忆（semantic / episodic / procedural）缺了关键的一层，应拆成四层：

| 层 | 定义 | 持久性 | 更新机制 |
|---|---|---|---|
| **Knowledge** | 「什么是真的」——事实、结构、可验证的断言 | 无限期 | **取代**（supersession）：新事实 → 旧事实标记为已被改进，两者都保留 |
| **Memory** | 「发生了什么」——经历、观察、对话内容 | 艾宾浩斯衰减 | **遗忘**（decay）：自然衰减，除非被巩固（recurring pattern → survive） |
| **Wisdom** | 「什么管用」——从经验提炼的行为模式、做法 | 持久但不衰减 | **证据门槛修订**（evidence-gated）：跨会话验证次数达标才晋升 |
| **Intelligence** | 「推理能力」——当前决策周期内的推理过程 | 推理时短暂存在 | 不适用 |

**核心洞察**：层的区别不在「存的是什么东西」，而在「这条数据被更新的方式」。内容类型只是次要启发式——只有可验证的、有来源标注的断言才默认进 Knowledge；从经验推导的行为指令默认进 Wisdom。

---

## 3. 四个边界案例（论文原文，精确区分）

### 案例 1：「用户偏好深色模式」
→ **Knowledge**。可验证的事实。如果偏好变了，旧偏好被取代但不消失——你知道用户「曾经」喜欢深色模式。

### 案例 2：「用户问 UI 问题时，先检查主题偏好」
→ **Wisdom**。行为指令。只有当跨多次会话验证确认后才固定下来——来自单次观察的「预测」可以自由变更，来自三次以上独立会话验证的晋升为「核心模式」，无矛盾经历十次以上巩固周期的晋升为「锚点」。

### 案例 3：「用户昨天提过深色模式」
→ **Memory**。暂时观察。如果不重复出现就该衰减——一次性观察不应永久占据检索带宽。

### 案例 4：「梯度裁剪超过 1.0 会破坏 ResNet-50 训练的稳定性」
→ **既是 Knowledge 也是 Wisdom**。可验证的经验发现（Knowledge），同时也推导出一个行为指令「设置梯度裁剪 ≤1.0」（Wisdom）。**同一观察可以同时产生两条条目，分别按不同的持久化语义处理——这是刻意设计，不是 bug。**

---

## 4. 对我们的项目的含义

### 4.1 我们当前做了什么

- CoALA 三类的 semantic 类型，实际合并了 Knowledge + Wisdom 两个概念。
- 用 keep_score（入库筛选）+ boost（检索排序）+ access.count（证据累积）+ applicability（适用条件）做了一层粗筛和证据追踪。
- 方向③（重要度分类法）的 access-gain 回馈机制，在方向上与论文的「evidence-gated revision」一致，只是门槛没分那么细（论文分三档：单次→预测、三次→核心、十次→锚点）。

### 4.2 论文明确说是可行的简化

> *"An alternative design would collapse Knowledge and Wisdom into a single layer with a stability-tier field and a source-attribution flag. This is a viable simplification, but it forces a single update mechanism to handle both supersession and evidence-gated revision, which are semantically distinct operations."*

### 4.3 未来如果要做真正的 Knowledge/Wisdom 拆分

需要回答的关键设计问题：

1. **拆分点在哪？** 按更新机制拆分，而非按内容类型。`superseded_by` 链（取代）和 `access.count` 门槛（证据修订）是两种不同的操作，不能共用一个更新路径。
2. **新字段长什么样？** 论文暗示的方向：`stability_tier`（prediction / core / anchor）+ `source_attribution`（可验证来源 vs 个人推断）。我们现有的 `host` + `provenance` + `boost` 已经在往这个方向走。
3. **什么时候该触发 superseed vs decay vs gate？** 目前的 `keep_score` 只覆盖了 decay 逻辑；supersession 和 evidence-gating 还没有独立触发机制。
4. **三层怎么在检索时协作？** 同一次检索，Knowledge 条目不衰减，Memory 条目按时间衰减，Wisdom 条目按稳定性加权——三套不同的排序权重需要独立维护。

---

## 5. 经验教训

### 5.1 讨论中被纠正的错误认知

| 原来的想法 | 为什么不对 | 修正后 |
|---|---|---|
| 「知识是静态的、不区分时间状态」 | 知识也有版本迭代，旧版本有历史查询价值 | 知识的更新方式是取代（supersession），不是不更新 |
| 「semantic = 知识，应存知识库而非记忆库」 | 内容形态不是区分标准 | 区分标准是更新机制：取代 vs 衰减 vs 证据门槛 |
| 「知识库和记忆库应该分开」 | 两者可以合并，论文明确说可行 | 分开还是合并是工程取舍，不是绝对对错 |

### 5.2 核心教训

**「记忆 vs 知识」的边界不在内容、不在分类名、不在有没有时间维度——而在更新机制。** 同一个事实「3D 预演台三层成本阶梯省 token 60-70%」，存进系统后：
- 如果将来发现更好的方法，该条目被取代但不消失 → 按 Knowledge 逻辑处理
- 如果在不同场景下反复被验证有效，该条目的稳定性提升 → 按 Wisdom 逻辑处理
- 这两套逻辑不应该挤进同一个 `boost` 字段里，需要独立的更新路径

这个发现将作为 v2.0+ 的 Memory Model 设计输入。

---

## 6. 参考

- Sumers, Yao, Narasimhan, Griffiths (2024). *Cognitive Architectures for Language Agents*. TMLR. arXiv:2309.02427
- *The Missing Knowledge Layer in Cognitive Architectures for AI Agents* (2026). arXiv:2604.11364
- Zhang et al. (2024). *A Survey on the Memory Mechanism of LLM-based Agents*. arXiv:2404.13501
- Mem0 官方文档：*RAG vs Memory* 区分
- Zep Graphiti 双时态模型（valid_from / invalid_at 四时间戳）