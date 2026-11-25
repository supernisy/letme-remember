# 新机落地：从「数据搬过去」到「当场能用」

## Why

`2026-11-25-memory-migration` 解决了「把筛选后的记忆装进加密包、在新机解开」。
但真正换电脑时还差最后一公里：

- 新机上没有程序，包内也没有任何安装说明——手边只有旧机的对话，而新机上看不到；
- 导入完成后用户不知道下一步做什么，也无法判断「现在到底能不能用」；
- 索引是否重建成功、根密钥在不在、检索是否真的能命中，全靠自己试；
- 新机首次导入没有私有 git 提交，审计历史从换机这一刻断层；
- 机器相关的 `data_dir` 与可移植设置（报告条数、注入预算）被一同丢弃，新机回到全默认。

因此需要把「落地」补成一条可验证的链路：**包自解释 → 导入收尾 → 一条命令自检 → 端到端演练**。

## What Changes

- 新增 `doctor` 子命令：数据目录、索引、检索、根密钥、加密库、配置漂移、私有 git、迁移包、运行环境九类检查，分 `OK` / `WARN` / `FAIL` 三级；有 `FAIL` 时退出码为 8。自检 MUST NOT 修改数据、MUST NOT 顺手重建索引。
- 迁移包内新增三份明文文件：`SETUP.md`（新机四步与错误对照表）、`ENVIRONMENT.json`（打包环境快照）、`requirements.txt`（依赖清单快照）。三份文件 MUST NOT 含旧机绝对路径与任何记忆正文。
- 导入收尾新增四件事：合并可移植配置（不覆盖新机已有、不搬 `data_dir`）、重建 `MEMORY.md`、写入一条导入审计、在私有 git 提交 `import:` 记录。
- 导入报告新增「下一步」三条命令，不再只报数字。
- 新增 `LMR_HOME` 环境变量：整体搬走家目录（数据、密钥、用户级配置），用于在同一台机器上演练换机与隔离测试。
- 新增端到端演练：旧机与新机各一套家目录，新机那侧全部走真实命令行（导入 → 检索 → 自检）。

## Capabilities

### New Capabilities

无。本次是对既有 `migration` / `cli` 能力的补完。

### Modified Capabilities

- `migration`：包内容增加三份落地文件；导入收尾增加配置合并、审计与 `MEMORY.md` 重建；`MEMORY.md`、`audit.log`、`config.json` 的处理规则明确化。
- `cli`：新增 `doctor` 子命令与退出码 8；`import` 输出增加「下一步」。

## Impact

- 新增 `lmr/doctor.py`；`lmr/cli.py` 增加命令与带退出码的输出类型。
- `lmr/migrate_pack.py`：新增环境快照、落地说明渲染、配置合并、审计与提交。
- `lmr/config.py`：新增 `LMR_HOME`；`lmr/backup.py` 的密钥路径改为跟随 `HOME_DIR`。
- `lmr/errors.py`：新增退出码 8（环境自检未通过）。
- 测试：新增 `tests/unit/test_doctor.py`（8 例）与 `tests/e2e/test_new_machine_drill.py`（2 例）。
- 依赖：不新增。
