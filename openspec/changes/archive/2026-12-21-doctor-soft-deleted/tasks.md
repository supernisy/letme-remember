# Tasks

## 1. 修复

- [x] 1.1 `lmr/doctor.py`：导入 `frontmatter`；`_count_store()` 跳过 `deleted: true` 的 store 文件，解析失败仍计活跃
- [x] 1.2 新增单测 `tests/unit/test_doctor.py`：软删除条目后 `entries` 活跃数减一、`index` 保持 `OK`

## 2. 验证与归档

- [x] 2.1 `tests/unit/test_doctor.py` 通过
- [x] 2.2 真实库运行 `python mem.py doctor`：`index` 由 WARN 转 OK（无「与文件数不一致」）
- [x] 2.3 全量测试全绿（基线 350 passed / 20 subtests）
- [x] 2.4 `openspec validate 2026-12-21-doctor-soft-deleted --strict` → 归档 → 提交推送（先查远端）
