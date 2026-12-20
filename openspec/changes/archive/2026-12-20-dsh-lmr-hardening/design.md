# Design：DSH 接入归档与引擎契约加固

## 背景约束

- DSH 侧已按「先清后堵」完成数据收敛与 JS 闸门，且明确 `host` 只是来源标签、两端共享同一库。
- 回写提出四项引擎侧问题：serve 回包契约与文档不符、`recall` 非纯读且索引非 WAL、`recall`/`inject` 不带 `host`/`path`、`record` 类型帮助口径过期且 `host` 不在候选字段。
- 读路径挂在用户输入上同步阻塞，**每轮自动召回必须可做到零写入**，这比访问计数重要。

## D1：serve 契约以规范为准，接口不再靠口头约定

- 响应成功：`{"ok":true,"results":[...]}`；失败：`{"ok":false,"error":"..."}`；`ping` 返回 `{"ok":true,"pong":true}`。
- `results` 每项字段：`id`、`abstract`、`type`、`score`、`semantic`、`host`、`path`。
- 请求可带 `"readonly": true`，透传至 `Index.recall(..., readonly=True)`。
- 客户端 `client_recall(..., readonly=False)` 新增可选参数；不传时保持旧行为（写访问计数），避免改变现有调用语义。
- 把该契约写进 `hook-contract` 规范，杜绝「按提示词实现却永远解析失败」再次发生。

## D2：纯读召回，而不是全局切 WAL

- 新增 `Index.recall(..., readonly=False)`：
  - `readonly=True` 或环境变量 `LMR_READONLY=1`：跳过 `self.sync()`；用 `sqlite3.connect("file:...?mode=ro", uri=True)` 打开索引；不写访问计数、不 `commit`；索引文件不存在时抛 `InternalError`（明确提示先 `rebuild`）。
  - 环境变量 `LMR_SKIP_ACCESS_LOG=1`：仍允许同步索引，仅跳过访问计数。
- 语义打分 `_semantic_scores` 接受 `readonly` 参数，只读时也走只读连接，避免 `_connect()` 里的建表脚本在只读挂载上写库。
- 不切 WAL：WAL 只缓解锁竞争、不消除「召回写访问计数」本身，且会引入 `-wal/-shm` 附属文件；只读连接直接满足「零写入」且无副作用。
- CLI：`recall --readonly`；`inject` 沿用 `LMR_SKIP_ACCESS_LOG=1` 即可跳过计数（`inject` 仍会写派生的 `MEMORY.md`，不宣称纯读）。

## D3：`host` / `path` 随召回结果返回，注入行带来源

- 索引 `memories` 表已有 `host` 列；`recall` 结果字典补 `"host": row["host"]`（`path` 原本已有）。
- `build_memory_md` 两条分支（有 query 召回 / 无 query 全量）都输出 `- 摘要 [id|host]`，空宿主用 `unknown` 占位；与 DSH 注入行一致，两端看到同一套来源标注。
- 不在本轮给引擎注入块加块首声明（宿主各自的注入包装层负责；引擎只保证行格式）。

## D4：`record` 口径对齐

- `CANDIDATE_FIELDS` 加入 `"host"`，CLI 增加 `--host`，`cmd_record` 的字段循环自动透传到 `store.build_candidate`（已有 `schema.normalize_host` / `infer_host_from_author`）。
- `record --type` 帮助改为 CoALA 三类；`schema.canonical_type` 仍兼容旧九类名。

## D5：共享防稀释判据（引擎原语，不强制拦截）

- 新增 `lmr/dedupe.py`：
  - `normalize(text)`：去空白与中英标点、转小写；
  - `bigrams(text)` / `similarity(a, b)`：字符二元组集合，`inter / min(|A|,|B|)` 包含式分母（中文短句稳、零分词零模型）；
  - `NOISE_PATTERNS`：与 DSH `lib/dedupe.js` 同源的 9 组运行时噪音形状；
  - `noise_hit(text)`、`check(abstract, conclusion, existing, reject_at=0.62, near_at=0.45)`。
- 新增只读 CLI `mem.py check-duplicate --abstract ... [--conclusion ...] [--limit N]`：
  - 用 `recall --readonly` 式检索（只读、不写计数）取相关候选，逐条算相似度；
  - 输出 `{"noise": <命中规则序号或 null>, "blocked": bool, "collisions": [{"id","host","similarity","level"}]}`，命中时 `blocked=true`；
  - 不落盘、不改 store；调用方（宿主 hook / 模型）据此选择取代、放弃或改写。
- 阈值与 DSH 保持一致（同义 `≥0.62`、近似 `0.45–0.62`），避免两端各自漂移。
- 不把闸门默认塞进 `store.record`：同名更新是既有合法语义，且测试与存量流程依赖默认写入；闸门属于调用方纪律，引擎提供判据与检查命令。

## 风险与边界

- 只读模式跳过 `sync()`，因此召回结果只覆盖已建索引的条目；写入方仍应正常 `sync`/重建，`doctor` 的试查会提示索引滞后。
- `host` 可能为空（存量条目），所有展示使用 `unknown` 兜底，不改变存储。
- DSH 侧代码不在本仓库，本变更只归档其事实并在规范中固定引擎侧契约；若后续要仓储化，另开变更迁移为 `lmr/host/dsh.py`。
