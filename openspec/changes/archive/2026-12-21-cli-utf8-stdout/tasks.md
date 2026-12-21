# Tasks

## 阶段一：复现与锚定

- [x] 1.1 在清空 `PYTHONUTF8` / `PYTHONIOENCODING` 的环境下复现 GBK 输出（判据：stdout 字节含 `\xb1\xe0\xc2\xeb`，UTF-8 解码报 invalid start byte）
- [x] 1.2 新增回归用例 `test_cli_output_is_utf8_regardless_of_locale`：给子进程设 `PYTHONIOENCODING=gbk` 且移除 `PYTHONUTF8`，跑 `record`→`recall`→`show <中文 id>`，断言 UTF-8 可解码、中文无 U+FFFD、`show` 退出码 0（判据：修复前该用例必红）
- [x] 1.3 复现落盘侧同类缺陷：同环境跑 `python -m pytest tests/unit/test_doctor.py -q`，确认 `test_soft_deleted_entry_not_counted_active` 因 `index.py:217` 读到 GBK 字节而抛 `UnicodeDecodeError: 0xc8`（判据：修 stdout 后该用例仍红 → 证明是第二处缺陷）
- [x] 1.4 铁证对照：同环境写同一中文串，不带 `encoding` 落盘 `c8 ed c9 be…`（GBK）、带 `encoding="utf-8"` 落盘 `e8 bd af…`（判据：字节可核对）
- [x] 1.5 巡检真实库是否存在既有脏数据：递归解码 `~/.letme-remember/data` 下全部 `.md/.json/.jsonl`（判据：1583 个文件 0 个非 UTF-8 → 确认无需迁移，见 design D6）

## 阶段二：实现

- [x] 2.1 在 `lmr/cli.py` 增加 `_force_utf8_streams()`：对 `sys.stdout` / `sys.stderr` 调 `reconfigure(encoding="utf-8", errors="replace")`，用 `hasattr` 兜掉无该方法的流（判据：`serve` 的 stderr 日志同为 UTF-8）
- [x] 2.2 在 `main()` 起始处调用它；确认 `import lmr.cli` 不触发重配置（判据：1.2 用例 + 一条 import 不变式断言）
- [x] 2.3 把 5 处裸 `path.write_text(frontmatter.render(meta, body))` 改走 `frontmatter.write_file(path, meta, body)`：`store.py:289/307/325`、`cli.py:806/846`（判据：AST 扫描 `lmr/` 下不再有缺 `encoding` 的 `write_text`；剩余 3 处 `tarfile.open` 为归档模式误报）
- [x] 2.4 新增回归用例 `test_store_writes_are_utf8_regardless_of_locale`：GBK 子进程环境跑 `record`→`archive`→`unarchive`→`soft-delete`，递归断言库内文本文件恒为合法 UTF-8 且中文正文在盘（判据：2.3 未做时该用例必红）

## 阶段三：验证与收尾

- [x] 3.1 干净环境（无 UTF-8 环境变量，代码页 936）跑全量 `pytest -q`：**355 passed / 20 subtests passed**（141.85s），≥ 350 基线（判据达成：本变更核心验收——不再依赖环境）
- [x] 3.2 带 `PYTHONUTF8=1` + `PYTHONIOENCODING=utf-8` 再跑一遍全量：**355 passed / 20 subtests passed**（144.57s），与 3.1 数字完全一致（判据达成：两种环境等价）
- [x] 3.3 `openspec validate 2026-12-21-cli-utf8-stdout --strict` 通过（`Change '2026-12-21-cli-utf8-stdout' is valid`）
- [ ] 3.4 `openspec archive 2026-12-21-cli-utf8-stdout --yes` 归档并合并进 `openspec/specs/cli/spec.md`
- [ ] 3.5 信箱回写 WorkBuddy：引擎已修（输出 + 落盘两处）+ 其 `lmr_recall.py` hook 仍建议补 `env["PYTHONIOENCODING"]="utf-8"` 以兼容旧版；并说明 #03 的 `8019f7c` 是 doctor 计数、与本变更不同题、无冲突
