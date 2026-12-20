# DSH 双向接入归档与引擎契约加固

## Why

2026-12-20 DSH 侧自写插件 `dsh-lmr` 完成对 LMR 共享记忆库的双向接入（读：会话前注入；写：`lmr_remember` + 会话结束蒸馏候选），并做了数据清理与写入防稀释闸门。DSH 侧未走 OpenSpec，只在 `DSH-PROGRESS.md` 与回写文档中留痕；本次由引擎侧补建变更归档，并把回写中四项需要引擎配合的契约缺口一次修掉。

回写文档：`C:\Users\super\WorkBuddy\2026-11-10-20-12-59\DSH侧接入回写-清理结果与引擎反馈.md`

**双方口径**：`host` / `author` 只是来源标签，两端维护的是**同一份库**。真正的风险不是写不进去，而是把重复、一次性、运行时的东西写进去把库稀释。

## DSH 侧已实施事实（归档，不在本仓库改代码）

| 项 | 前 | 后 |
|---|---|---|
| 活跃库内真重复组 | 1 组 5 条（全为 DSH 冒烟自造） | 0 组 |
| 失效标记 | 3 | 9（6 条 `invalidate --by`） |
| `staging/` DSH 候选 | 20 文件 / 32 条 | 5 文件 / 8 条（剔 28 条运行时噪音 + 2 条跨文件重复 + 2 条撞库） |
| 唯一 canonical | — | `procedural--dsh-桌面端实机确认-1849` |
| `mem.py doctor` | exit 0 | exit 0 |

DSH 侧防稀释机制：

1. 写入前闸门（`dsh-lmr/lib/dedupe.js`）：9 组噪音形状直接退回；字符二元组包含式相似度 `≥0.62` 判同义退回、`0.45–0.62` 判近似退回；退回时带撞车条目的 `id + host + 相似度`，由模型自行选择取代 / 放弃 / 改写；`supersedes=<旧id>` 写成功后自动 `invalidate 旧 --by 新`；`force:true` 仅作误判兜底。
2. 蒸馏候选剪枝：同批内部重复、撞已有 staging 候选、撞活跃库、噪音形状四类剔除，剔空删文件。
3. 转录源头收紧：只收 `{user, model}`，不再把 `runtime-context` 喂进蒸馏。
4. 注入来源标注：`摘要 [定位标识|写入宿主]`，块首声明「宿主只是来源标签，两端是同一份库」。
5. 实测：两次被退回的 `lmr_remember` 调用后 store 文件数 751 → 751；服务召回 1000ms → 129ms（修掉按裸数组解析 `{"ok":true,"results":[...]}` 的错误）。

## What Changes

（引擎侧，本仓库）

1. **常驻服务响应契约写进规范并固定**：`serve` 响应为 `{"ok":true,"results":[...]}` / `{"ok":false,"error":"..."}`；结果项新增 `host` 与 `path`；请求支持 `"readonly": true`；`client_recall` 同步支持 `readonly`。
2. **`recall` 纯读模式**：新增 `--readonly`、`LMR_READONLY=1`（完全只读：`mode=ro` 连接、跳过 `sync()`、不写访问计数）与 `LMR_SKIP_ACCESS_LOG=1`（仅跳过访问计数）；只读时索引不存在给出明确错误而非隐式建库。
3. **`recall` / `inject` 结果携带 `host` 与 `path`**：引擎召回结果直接返回 `host`（已存在于索引表）与 `path`；注入目录行改为 `- 摘要 [id|host]`，与 DSH 侧格式一致。
4. **`record` 口径对齐**：`--type` 帮助改为 CoALA 三类（`semantic` / `episodic` / `procedural`）；`host` 进入 `CANDIDATE_FIELDS` 并新增 `--host` 参数（写入仍按 `schema.normalize_host` 归一）。
5. **共享防稀释判据原语**：新增 `lmr/dedupe.py`（噪音形状 + 字符二元组包含式相似度）与 `mem.py check-duplicate --abstract ...` 只读检查命令，供 WorkBuddy 侧或任意宿主在写入前复用与 DSH 相同的阈值；不默认拦截 `record`（同名更新与既有测试语义不变，命中后由调用方决定取代/放弃/改写）。

## Non-Goals

- 不改 DSH 侧 `dsh-lmr` 插件代码与 `~/.dsh` 配置。
- 不把索引切到 WAL（只读模式已解决零写入诉求，避免新增 `-wal/-shm` 文件副作用）。
- 不迁移或重写历史记忆；不改变 `record` 默认写入语义。
- 不改本次之前已归档的 hook 超时预算与坏件清理逻辑。

## Impact

- `lmr/index.py`、`lmr/serve.py`、`lmr/cli.py`、`lmr/config.py`、新增 `lmr/dedupe.py`
- `openspec/specs/cli`、`openspec/specs/hook-contract`、`openspec/specs/injection`（经本变更增量更新）
- 新增测试：纯读召回零写入、`host/path` 返回、注入行格式、`record --host` 与帮助口径、serve 载荷、`check-duplicate`
