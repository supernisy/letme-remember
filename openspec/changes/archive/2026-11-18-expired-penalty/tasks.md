# Tasks: invalid_at 从硬排除改为可配 penalty

## 前置
- [x] OpenSpec change 已创建
- [x] spec delta 已写（governance + retrieval）
- [x] openspec validate 通过
- [x] specgate bridge → lint → plan 产出两包

## 实现
- [x] `lmr/config.py`：DEFAULT_SETTINGS 新增 `expired_penalty: 0.1`
- [x] `lmr/index.py`：recall 中 invalid_at 从 `continue` 改为 `penalty *= expired_penalty`
- [x] `lmr/index.py`：过期条目跳过 recency 衰减（避免双重衰减）
- [x] `lmr/index.py`：archived=1 条目保持硬排除不变

## 测试
- [x] invalid_at 条目降权但可见（不消失）
- [x] superseded_by + invalid_at 叠加验证
- [x] expired 条目不叠加 recency
- [x] archived 条目硬排除
- [x] --as-of 行为不变
- [x] 全量回归（pytest + gate）

## 收尾
- [x] openspec archive
- [x] 手动验证：数据库造一条 invalid_at 条目，默认检索能看到它（在底部）