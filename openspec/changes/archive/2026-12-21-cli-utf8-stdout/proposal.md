# Proposal: CLI 输出与落盘强制 UTF-8

## Why

`mem.py` 用 `json.dumps(..., ensure_ascii=False)` 打印结果（`lmr/cli.py:171`），输出字节编码取决于
`sys.stdout` 的编码。Windows 中文环境下 stdout 被重定向为管道时（宿主 hook、插件、测试都是管道调用），
Python 按 ANSI 代码页 GBK 编码，**中文内容全部变成 GBK 字节**：

实测（清空 `PYTHONUTF8` / `PYTHONIOENCODING` 后）：

```
record stdout 前 40 字节: b'{\r\n  "id": "semantic--\xb1\xe0\xc2\xeb\xcc\xbd\xd5\xeb",\r\n  "pat'
按 UTF-8 解码失败: 'utf-8' code can't decode byte 0xb1 in position 22
按 GBK 解码 -> {"id": "semantic--编码探针", ...}
```

后果按严重度排列：

1. **落盘数据损坏（比乱码更致命）**：写回路径用 `path.write_text(frontmatter.render(meta, body))`
   未指定 `encoding`，Windows 中文环境按 ANSI 代码页落盘；而 `index.py:217` 与全部 `read_text`
   一律按 UTF-8 读 —— 同一条记录写完**当场读不回来**，抛
   `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xc8`。同环境实测铁证：

   ```
   不带 encoding 落盘: 6e 61 6d 65 3a 20 c8 ed c9 be b3 fd cc bd d5 eb   # GBK「软删除探针」
   带   encoding 落盘: 6e 61 6d 65 3a 20 e8 bd af e5 88 a0 e9 99 a4 ...   # UTF-8 同串
   ```

   中招 5 处：`store.py:289`（archive）/ `307`（unarchive）/ `325`（soft-delete）、
   `cli.py:806`（edit save）/ `846`（rollback），全是「读 UTF-8 → 改 frontmatter → 写回」的
   闭环，读写编码不对称即自我损坏。巡检真实库 1583 个 `.md/.json/.jsonl` 当前**全部合法 UTF-8**
   （历史调用方都带 `PYTHONUTF8`，缺陷潜伏未爆），无既成事故，但任何不带该变量的调用都会写脏库。
2. **双端集成静默损坏**：调用方普遍按 UTF-8 解码（WorkBuddy 的 `~/.workbuddy/hooks/lmr_recall.py:133`
   就是 `encoding="utf-8"` 但没设子进程编码），中文摘要/定位标识变成 U+FFFD，注入的记忆正文与
   后续 `show <id>` 全部失效，且不报错。
3. **全量测试依赖环境**：`tests/e2e/test_cli_e2e.py` 以 `encoding="utf-8", errors="replace"` 解码，
   在干净环境下 7 个用例失败（343 passed / 7 failed），带 `PYTHONUTF8=1` 才 350 全绿。
   「基线 350 passed」实际只在特定环境成立，任何人换 shell 都会误判成回归。
   其中 `tests/unit/test_doctor.py::test_soft_deleted_entry_not_counted_active` 的失败**不是**
   stdout 问题，正是后果 1 的落盘污染：修完 stdout 后它在 GBK 环境仍红。
4. **中文定位标识天然存在**：`safe_slug()` 显式保留中文，写入与查询两端都会遇到。

## What Changes

1. `lmr/cli.py` 的 `main()` 入口统一把 `sys.stdout` / `sys.stderr` 重配为 UTF-8
   （`errors="replace"`，保证不可编码字符也不会二次抛错），使 CLI 输出与调用方环境无关。
2. 新增回归用例：在**强制 GBK 子进程环境**下跑 `record` → `recall` → `show <中文 id>` 全链路，
   断言 stdout 能按 UTF-8 解码且中文原样一致。
3. 在 `cli` 能力上补一条行为契约，把「输出恒为 UTF-8」钉成规格，避免后续实现退回。
4. 5 处裸 `path.write_text(frontmatter.render(...))` 改为复用既有 `frontmatter.write_file(path, meta, body)`
   （其内部已 `encoding="utf-8"`）：修掉落盘侧同一类 locale 依赖，同时让「frontmatter 写盘只剩一个入口」，
   杜绝后续新增写回点再漏 encoding。
5. 新增落盘回归用例：GBK 子进程环境下跑 `record` → `archive` → `unarchive` → `soft-delete`，
   递归断言库目录内所有 `.md/.json/.jsonl` 字节恒为合法 UTF-8，且中文正文在盘原样可读。

## Non-Goals

- 不改调用方（各宿主 hook）如何设置自身 locale 或环境变量；引擎只保证自己吐的是 UTF-8。
- 不改数据落盘格式与 `ensure_ascii=False` 的可读性取舍（store 文件**应当**是 UTF-8，本变更是把写侧对齐到读侧）。
- 不引入 `--encoding` 之类新选项；UTF-8 是唯一对外编码与落盘编码。
- 不迁移历史数据：巡检已确认真实库无 GBK 落盘文件（见 `design.md` D5），无需修数据。
- 不改 `serve` 的 JSON 行协议字段（只要求其 socket 写出同样走 UTF-8，本变更已覆盖 stderr 日志）。

## Impact

- 能力：`cli`（新增「输出恒为 UTF-8」「落盘恒为 UTF-8」两条契约）。
- 代码：`lmr/cli.py`（`main()` 前置一处重配置 + 2 处写回改走 `frontmatter.write_file`）、
  `lmr/store.py`（3 处写回改走 `frontmatter.write_file`）。
- 测试：`tests/e2e/test_cli_e2e.py`（新增 2 个编码回归用例）。
- 双端：WorkBuddy 的 `lmr_recall.py` hook 与 DSH 的 `dsh-lmr` 插件不再依赖调用方设置
  `PYTHONIOENCODING`；DSH 侧保留该环境变量作为对旧版引擎的兼容。
- 无数据迁移、无接口签名变化、无退出码变化。
