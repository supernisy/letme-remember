# Design: CLI 输出强制 UTF-8

## 背景约束

- 引擎被多宿主以**子进程 + 管道**方式调用（WorkBuddy hook、DSH `dsh-lmr`、测试），
  调用方一律按 UTF-8 解码；而 Windows 中文环境管道下 Python 默认按 GBK 输出。
- 中文是常态而非例外：`safe_slug()` 保留中文，条目 id、abstract、conclusion 都可能是中文。
- 修复必须**与调用方环境无关**：不能要求每个宿主都记得设 `PYTHONUTF8` / `PYTHONIOENCODING`。

## D1：在 `main()` 入口重配置流，而不是在每个打印点包一层

选：`main()` 起始处对 `sys.stdout` / `sys.stderr` 各做一次 `reconfigure(encoding="utf-8", errors="replace")`。

- 为什么不在 `print()` 处手工 `encode('utf-8')` 再写 buffer：CLI 有 20+ 个命令、多处 print，
  逐点改既漏又难维护；而且错误信息走 stderr 同样要 UTF-8。
- 为什么不用 `sys.stdout = io.TextIOWrapper(sys.stdout.buffer, ...)`：会丢掉原对象的
  `isatty`/换行等属性，且 `serve` 里已持有的引用不会更新；`reconfigure` 是原地改，最小侵入。
- 为什么放在 `main()` 而不是模块导入期：导入期改全局流会污染以库形式 `import lmr.cli` 的进程
  （GUI/测试直接 import 时不该被顺手改走），入口点生效才符合「CLI 契约」。

## D2：`errors="replace"` 而不是 `strict`

选：`errors="replace"`。

- 目标是不让编码问题二次伤害：某些代理对字符或旧数据里的孤立码位若触发 `UnicodeEncodeError`，
  会把一条正常查询变成崩溃。宁可丢字形也不能炸调用方。

## D3：判据用「强制 GBK 的子进程环境」而不是断言当前控制台

选：回归用例显式给子进程设 `PYTHONIOENCODING=gbk` 并移除 `PYTHONUTF8`，再断言 UTF-8 可解码。

- 为什么不是简单读 `sys.stdout.encoding`：那只反映测试进程自己，不反映被修复的 CLI 子进程行为。
- 为什么必须清掉 `PYTHONUTF8`：那正是让旧代码「碰巧通过」的环境因素，留着就等于没测。

## D4：兼容旧版引擎仍由调用方兜底

DSH 插件继续在自己的 spawn env 里带 `PYTHONUTF8=1` / `PYTHONIOENCODING=utf-8`：引擎修复后这是冗余但无害，
而引擎未升级时它是唯一防线。WorkBuddy hook 同理建议补一行（见信箱）。

## D5：落盘侧改走既有 `frontmatter.write_file`，而不是给 5 处补 `encoding=`

选：把 `store.py:289/307/325`、`cli.py:806/846` 的
`path.write_text(frontmatter.render(meta, body))` 全部替换为 `frontmatter.write_file(path, meta, body)`。

- 为什么不逐点补 `encoding="utf-8"`：能修，但「render + write_text」这个组合本身是重复实现——
  `frontmatter.write_file` 早就存在且正是这个语义。留着裸写点，下次新增写回仍会漏；收敛到单一入口
  才能让缺陷不可复发（`grep 'write_text(frontmatter.render'` 应恒为 0 命中）。
- 为什么不设 `locale.setlocale` 或依赖 `PYTHONUTF8`：那是要求宿主环境配合，与「修复必须与调用方
  环境无关」这条背景约束直接冲突；而且进程级改 locale 会波及同进程的其它 I/O。
- 为什么不用 `Path.write_bytes(render(...).encode("utf-8"))`：与 `write_file` 等价但更啰嗦，
  且绕过了模块自己的写入口。
- `read_text(encoding="utf-8")` 与 `frontmatter.write_file` 现在严格对称：读写两侧都不再依赖 locale。

## D6：不迁移历史数据，因为巡检证明没有脏数据

`archive/unarchive/soft-delete/edit save/rollback` 都是「先按 UTF-8 读、再写回」。若某个库文件曾是
GBK，第一步 `read_text(encoding="utf-8")` 就会当场抛错，损坏无法静默留存。因此只需一次性确认现状：
真实库 `~/.letme-remember/data` 下 1583 个 `.md/.json/.jsonl` 文件**全部可被 UTF-8 无损解码**
（脚本 `C:\dsh\scratch\collab-test\audit_store_encoding.py`）。结论是无脏数据、不需迁移；
本变更只堵写入口，避免将来产生无法读回的脏文件。
