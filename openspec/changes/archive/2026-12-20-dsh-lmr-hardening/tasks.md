# Tasks

## 0. 归档 DSH 侧已完成事实（本次补走 OpenSpec）

- [x] 0.1 proposal 记录 DSH 侧清理结果（活跃库真重复 0 组、失效 9、staging 20 文件/32 条 → 5 文件/8 条、doctor exit 0）
- [x] 0.2 proposal 记录 DSH 侧防稀释机制（噪音形状、二元组包含式相似度阈值 0.62 / 0.45、supersedes、候选剪枝、转录只收 user/model、注入行 `[id|宿主]`）
- [x] 0.3 记录回写四项引擎侧缺口与本次修复映射

## 1. serve 响应契约

- [x] 1.1 `serve._recall_json` 输出 `host`、`path`，并接受 `readonly` 参数透传 `Index.recall`
- [x] 1.2 `_handle` 解析请求 `readonly`；`client_recall` 支持 `readonly=False` 可选参数
- [x] 1.3 更新 `serve.py` 协议文档字符串为 `{"ok":true,"results":[...]}` 与只读说明
- [x] 1.4 契约写入 `hook-contract` 规范（本变更 delta）

## 2. recall 纯读模式

- [x] 2.1 `Index.recall(..., readonly=False)`：只读连接（`mode=ro`）、跳过 `sync()`、跳过访问计数与 commit
- [x] 2.2 `Index._connect_readonly()`；`_semantic_scores(..., readonly=...)` 只读路径不建表
- [x] 2.3 环境变量 `LMR_READONLY=1` 强制只读；`LMR_SKIP_ACCESS_LOG=1` 仅跳过访问计数
- [x] 2.4 CLI `recall --readonly`
- [x] 2.5 只读且索引缺失时返回明确 `InternalError`（提示先 rebuild）

## 3. host / path 贯通

- [x] 3.1 `Index.recall` 结果加入 `host`
- [x] 3.2 `build_memory_md` 注入行改为 `- 摘要 [id|host]`，空宿主用 `unknown`
- [x] 3.3 `record` 增加 `--host`，`host` 加入 `CANDIDATE_FIELDS`；`--type` 帮助改为 CoALA 三类
- [x] 3.4 WorkBuddy `lmr_recall.py` 钩子同步：serve 请求带 `readonly:true`，注入行带 `[id|host]`，兜底 `LMR_SKIP_ACCESS_LOG=1`（备份 `.bak-20261220-dsh`）

## 4. 共享防稀释判据原语

- [x] 4.1 新增 `lmr/dedupe.py`（normalize / bigrams / similarity / NOISE_PATTERNS / noise_hit / check）
- [x] 4.2 新增 `mem.py check-duplicate --abstract ... [--conclusion ...] [--limit N]`，只读检索 + 相似度判定，输出 `noise / blocked / collisions`
- [x] 4.3 与 DSH `lib/dedupe.js` 同阈值（0.62 / 0.45）与同源噪音形状

## 5. 测试与验证

- [x] 5.1 单元测试：纯读零访问计数、`LMR_READONLY`/`LMR_SKIP_ACCESS_LOG`、`host/path` 返回、注入行格式
- [x] 5.2 单元测试：serve `_recall_json` 含 `host/path` 且只读不写计数、`client_recall` 只读字段
- [x] 5.3 单元测试：`dedupe` 相似度/噪音/阈值；CLI `check-duplicate` 输出与零写入
- [x] 5.4 e2e：`record --host dsh` → `show` 含 host；`recall --readonly` 成功且访问计数不变；`record -h` 口径
- [x] 5.5 全量测试通过

## 6. 文档与归档

- [x] 6.1 `docs/` 补充多宿主共享库、来源标签与只读召回说明（按现有文档结构落点）
- [x] 6.2 `openspec validate` 通过并归档变更，spec delta 合并进主规范
- [x] 6.3 提交并先查远端状态再推送
