# 方向①：取代→合并+多维留存

## 背景

superseded_by 硬取代导致不同维度的旧记忆被沉底，同一主题多条记忆相互覆盖丢失信息。

## 变更摘要

1. **仲裁四结局**：ADD/MERGE/REPLACE/UNDATED——MERGE 时两条平行存活不打 superseded_by
2. **applicability 索引化**：memories 表加四列（app_audience/scenario/time/precondition），检索加权过滤
3. **冲突打分排序**：host_trust_scores 辅助决策，不自动裁决

## 影响范围

- 仲裁层、索引层、检索排序、配置