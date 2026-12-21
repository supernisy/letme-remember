# doctor 活跃条目计数排除软删除条目

## Why

2026-12-21 回归测试跑 `python mem.py doctor` 报了一条假警报：

```
[WARN] 索引  索引 783 条（活跃 781），分词器 jieba==0.42.1，与文件数不一致
             → 运行 python mem.py rebuild
```

实际索引与文件完全一致（索引 783 行 = store 783 个文件，`fts`/`memories` 无缺行）。差额 2 条是 `deleted: true` 的软删除条目（清空回收站前的占位文件，检索已排除）：

- `_count_store()` 把 store 目录下所有 `.md` 都算「活跃」（783）；
- `_index_stats()` 的 `live` 只数 `archived=0 AND deleted=0`（781）；
- 两者口径不同 → 每次有软删除条目就必然 WARN，并给出 `rebuild` 这种治不好它的建议。

doctor 的判据必须准：把「正常」报成「要 rebuild」会让人对自检失去信任。

## What Changes

- `lmr/doctor.py` 的 `_count_store()` 读每个 store 文件的 frontmatter，`deleted: true` 的条目不纳入活跃计数；frontmatter 解析失败的文件仍计活跃（索引会把它判为漂移）。
- 新增单测：软删除条目后 `doctor` 的 `entries` 活跃数减一、`index` 保持 `OK`（不再误报 rebuild）。

## Non-Goals

- 不改「条目」检查的文案、不改 `_index_stats` 的 `live` 口径。
- 不处理前端清理历史遗留的 8 个未归档 change（其中 `2026-11-25-new-machine-handoff` 的 doctor 规范本应合并进主 `cli` 规范，另案处理）。
- 不把 `rebuild` 自动执行（doctor 只读不改数据）。

## Impact

- `lmr/doctor.py`（`_count_store` 约 10 行）
- `tests/unit/test_doctor.py`（+1 例）
- `openspec/specs/cli/spec.md`（本变更 delta 合并后新增一条 doctor 计数口径要求）
