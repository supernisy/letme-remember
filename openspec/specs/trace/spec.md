# trace Specification

## Purpose
TBD - created by archiving change 2026-11-18-edit-mode. Update Purpose after archive.

## Requirements

### Requirement: 蒸馏溯源链路

系统 SHALL 在蒸馏时记录完整溯源链：原始输入 → LLM 调用参数 → 原始候选 JSON → 审批决策 → 最终入库记忆 ID。

#### Scenario: 蒸馏时写入 trace

- **WHEN** 系统执行一次蒸馏操作（batch-distill 或 distill-chunk）
- **THEN** SHALL 在独立的 trace 表中写入一条 trace 记录
- **AND** 记录包含 trace_id、source_file、llm_model、llm_temperature、raw_candidate_json、approved_by、approval_decision、stored_memory_id

#### Scenario: 从记忆反向追查来源

- **WHEN** 用户查询某条记忆的溯源信息
- **THEN** 系统 SHALL 通过 stored_memory_id 查 trace 表，返回完整的蒸馏链路信息
- **AND** 用户可通过 source_file 定位原始对话 transcript

#### Scenario: 分块蒸馏的溯源

- **WHEN** 蒸馏使用分块模式（distill-chunk）
- **THEN** trace 记录 SHALL 额外包含 chunk_range（start/end 字符位置）
- **AND** 每条 chunk 蒸馏出的候选记忆各自关联到同一 source_file 的不同位置区间
