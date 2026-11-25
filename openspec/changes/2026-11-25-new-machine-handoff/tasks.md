# 实施任务清单 — 新机落地

> 依赖顺序：家目录隔离 → 自检 → 包自解释 → 导入收尾 → 测试与文档。
> 括号内为该任务的完成判据。

## 1. 家目录隔离

- [x] 1.1 `config.py` 增加 `LMR_HOME`，`DEFAULT_DATA_DIR` / `USER_CONFIG_DIR` / `USER_CONFIG_PATH` 全部跟随（未设置时行为不变）
- [x] 1.2 `backup.py` 的密钥路径改为跟随 `HOME_DIR`，避免测试与演练读到真实密钥
- [x] 1.3 文档写明 `LMR_HOME` 的两个用途：同机演练换机、测试隔离

## 2. 自检命令

- [x] 2.1 `errors.py` 增加 `EXIT_UNHEALTHY = 8`；`cli.py` 支持带退出码的输出类型
- [x] 2.2 实现 `lmr/doctor.py`：目录可写（真写临时文件）、条目数、索引可读（直读 SQLite）、检索试查（直打 FTS）、加密库、根密钥、配置漂移、私有 git、迁移包、Python 版本
- [x] 2.3 未初始化目录直接判 `FAIL`，且不创建目录
- [x] 2.4 试查词过滤纯数字与单字，避免「2026 年」这种全能命中
- [x] 2.5 `doctor --json` 输出结构化结果
- [x] 2.6 单测 8 例覆盖：健康库、试查命中、未初始化、索引缺失、无根密钥、配置漂移、无 git、JSON 可序列化
- [x] 2.7 真实库运行：739 条、10 项全 `OK`、耗时约 2 秒

## 3. 包自解释

- [x] 3.1 `environment_info()`：记录 Python / SQLite / 分词器 / 加密库 / 平台 / 依赖清单
- [x] 3.2 `render_setup()`：新机四步、两种钥匙区别、断链说明、不含什么、三件不要做、错误对照表
- [x] 3.3 `_requirements_snapshot()`：打包时依赖清单原样带入，缺失时回落最小清单
- [x] 3.4 三份文件进入归档，且不含旧机绝对路径（导入时会改写正文路径，写进说明会变假话）

## 4. 导入收尾

- [x] 4.1 `_merge_config()`：只补新机缺失的可移植键，`data_dir` 永不导入
- [x] 4.2 `MEMORY.md` 不搬，按新库重建；`audit.log` 不搬，只追加一条导入记录
- [x] 4.3 `_git_commit()`：私有 git 提交 `import: 从 <包> 导入 N 条`，git 不可用时不阻断
- [x] 4.4 `_format_import()` 输出「下一步」三条命令，并报告配置合并项与审计结果
- [x] 4.5 试运行不得消耗短码：`record_success` 推迟到正式落盘前（真实演练发现：先 `--dry-run` 再正式导入会被自己的钥匙锁死）
- [x] 4.6 可移植配置改为白名单：只带 `DEFAULT_SETTINGS` 里的行为参数，`llm_*` 整族与凭据类键排除（`llm_key` 就在默认设置表里，黑名单法必然漏）
- [x] 4.7 导出时即裁剪配置，导入时再次过滤：凭据不随记忆走是原则，不靠单点保证

## 5. 演练与文档

- [x] 5.1 `tests/e2e/test_new_machine_drill.py`：旧机与新机各一套 `LMR_HOME`，新机全部走真实命令行
- [x] 5.2 演练断言：包内三份文件存在、导入输出含「导入完成」与「下一步」、求职类不在新机、附件随行、`recall` 命中、`doctor` 无 `[FAIL]`、git 有 `import:` 提交、配置继承、`MEMORY.md` 重建
- [x] 5.3 演练断言：错误短码不得在新机留下任何记忆文件
- [x] 5.4 `docs/migration.md` 增加「新机落地四步」「同机演练」「自检判据」，并改正包内容与配置合并说明
- [x] 5.5 演练覆盖「试运行 → 正式导入」顺序，防止短码被试运行吃掉
- [x] 5.6 演练断言包内配置不含 `data_dir`、`llm_api_key`、`llm_base_url`，且含纯行为参数
- [x] 5.7 真实库出包并在隔离家目录完成导入：445 条、7 份附件、`doctor` 0 `FAIL`、`recall` 命中、git 有 `import:` 提交
- [x] 5.8 全量测试通过（含既有 323 例与本次新增 10 例）

## 6. 一键落地与交付文档

- [x] 6.1 `scripts/switch-machine.cmd` + `switch-machine.ps1`：双击完成 找 Python → 装依赖 → 体检 → 试运行 → 导入 → 自检；任一步失败即停且不改数据
- [x] 6.2 Windows 中文交互放在 `.ps1`：实测 cmd 会把 UTF-8 批处理块按字节误解析（报「'defined' 不是内部或外部命令」），壳保持纯 ASCII
- [x] 6.3 `scripts/switch-machine.command`：macOS 双击对等实现，依赖 `.gitattributes` 锁 LF
- [x] 6.4 `docs/换机手册.md`：给人看，一页纸流程 + 463 个文件的清单 + 包内／新机／旧机三处目录结构
- [x] 6.5 `docs/换机执行手册-AI版.md`：给 AI 看，S1–S7 带命令、退出码判据、失败决策树、八条可复现验收、回滚与非交互注意
- [x] 6.6 包内 `SETUP.md` 改为「双击优先」，并加断言防止说明与脚本脱节
- [x] 6.7 两个脚本各自在隔离 `LMR_HOME` 下真实跑通：445 条、7 份附件、`doctor` 9 OK / 1 WARN / 0 FAIL
- [x] 6.8 `.gitattributes`：`.command` 强制 LF（带 CR 会 bad interpreter），`*.lmrpkg` 标为 binary
- [x] 6.9 实测八条验收：inspect 445 / store 445 / 附件 7 / 索引 445 / recall 命中 / audit 1 条 import / git 有 `import:` / doctor 退出码 0
- [x] 6.10 短码不可续签写入两份手册：过期只能重出包或改用根密钥
