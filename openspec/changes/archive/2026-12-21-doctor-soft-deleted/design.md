# Design：doctor 活跃计数与索引 live 口径对齐

## 背景

- `doctor` 是「能不能用」的判据：`index` 检查的意图是「索引行数与文件是否漂移」。
- store 下软删除条目（`deleted: true`）保留文件、检索排除；索引里它们 `deleted=1` 仍占一行。
- 旧实现：活跃 = store 文件数（含软删）；live = 索引 `archived=0 AND deleted=0`（不含软删）→ 有软删必然差 N → 假 WARN。

## D1：改活跃计数口径，而不是改 live 或拿 total 比

- `_count_store()` 读 frontmatter，跳过 `deleted: true`（大小写/`1`/`yes` 都当软删）。
- frontmatter 解析异常：仍计活跃（读不动的文件是索引漂移的真信号，不应被忽略）。
- 不改 `_index_stats()` 的 `live` 定义（`archived=0 AND deleted=0` 本来就是检索面的正确口径）。
- 不改成「files 总数 vs index total」：那会掩盖「索引活条目多于文件」这种真实漂移类型（软删占位也会让 total 相等但 live 不同）。
- 读取 780+ 文件只有几十毫秒级；doctor 本就允许只读扫描，可接受。

## D2：测试挂 `DoctorDegradationTest` 同文件

- 用 `MemTestCase.make()` 造一条 → `store.soft_delete(...)` → `doctor.run()`：
  - `entries` detail 含「活跃 0 条」（软删后）；
  - `index` 为 `OK`（不出现「与文件数不一致」）。
