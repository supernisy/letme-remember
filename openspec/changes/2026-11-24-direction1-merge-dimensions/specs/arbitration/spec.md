# Arbitration spec — 方向①

## ADDED Requirements

### Requirement: MERGE 结局——同主题不同维度平行存活
当两条冲突条目的 abstract 关键词重叠度小于 30% 时，仲裁层 SHALL 判定为不同维度，返回 MERGE 结局。MERGE 时 SHALL NOT 给旧条目打 superseded_by，两条条目平行存在于检索结果中，各自按其 applicability 条件被召回。

#### Scenario: 条目的 abstract 包含不同词汇
- **GIVEN** 两条冲突条目 applicabilities 重叠但 conclusions 讨论不同维度
- **WHEN** 两 abstract 关键词重叠度 < 0.3
- **THEN** 裁决返回 MERGE，不设 superseded_by

### Requirement: 冲突打分排序不自动裁决
当同维度条目需要新旧判定时，仲裁层 SHALL 输出 host_trust_scores。对冲突条目提供排序辅助信息而非自动裁决，裁决权在用户。

#### Scenario: 两条条目 host_trust 不同
- **GIVEN** host_a=manual（显式手写），host_b=workbuddy（推断）
- **WHEN** 两条条目需要判定新旧
- **THEN** host_trust_scores 中 a.trust 排在 b 之前，但不自动替换