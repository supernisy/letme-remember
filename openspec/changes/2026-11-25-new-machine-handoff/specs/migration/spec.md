# 迁移规格增量 — 包自解释与导入收尾

## MODIFIED Requirements

### Requirement: 迁移包内容
包 SHALL 包含筛选后的记忆、引用闭包附件、引用清单、manifest，以及三份落地文件：`SETUP.md`、`ENVIRONMENT.json`、`requirements.txt`。

三份落地文件 MUST NOT 包含任何记忆正文，MUST NOT 包含旧机绝对路径。`ENVIRONMENT.json` SHALL 记录打包时的 Python、SQLite、分词器、加密库版本与依赖清单；`SETUP.md` SHALL 包含新机四步操作、短码与根密钥的区别、以及常见错误对照表。

#### Scenario: 包内自带落地说明
- **GIVEN** 已生成迁移包
- **WHEN** 用根密钥解开并读取归档
- **THEN** 归档中存在 `SETUP.md`、`ENVIRONMENT.json`、`requirements.txt`
- **AND** `SETUP.md` 含 `python mem.py doctor` 与包内实际条目数
- **AND** `SETUP.md` 不含旧机数据目录的绝对路径

#### Scenario: 环境快照可用于对照装依赖
- **GIVEN** 新机需要确认运行环境
- **WHEN** 读取 `ENVIRONMENT.json`
- **THEN** 含 `format=lmr-env/1`、Python 版本、最低 Python 要求、SQLite 版本、分词器标识与依赖清单原文

### Requirement: 导入流程
导入 SHALL 依次完成：凭据校验、指纹校验、条目数校验、路径与来源改写、落盘、配置合并、索引重建、`MEMORY.md` 重建、审计记录。任一校验失败时 MUST NOT 改动既有数据目录。

落盘规则：

- `store/`、`attachments/`、`proposals/` 写入对应目录，同名条目默认不覆盖；
- `config.json` 只合并可移植键：`data_dir` MUST NOT 导入，新机已有的键 MUST NOT 被覆盖；
- `MEMORY.md`、`audit.log` MUST NOT 从包内写入，前者按新库重建，后者只追加一条导入记录；
- 三份落地文件 MUST NOT 落盘。

#### Scenario: 配置只补缺失键
- **GIVEN** 旧机数据配置里 `max_results=33`，新机配置里没有该项
- **WHEN** 执行导入
- **THEN** 新机配置文件出现 `max_results=33`
- **AND** `data_dir` 仍为新机自己的路径
- **AND** 新机已显式设置过的键保持原值

#### Scenario: 审计不留断层
- **GIVEN** 新机数据目录已初始化并有一次 `init` 提交
- **WHEN** 导入成功
- **THEN** 私有 git 中出现一条 `import:` 提交
- **AND** 数据目录 `audit.log` 追加一条导入记录

#### Scenario: 索引与目录重建
- **GIVEN** 导入完成且未指定 `--no-index`
- **WHEN** 导入结束
- **THEN** 索引按新库重建，`MEMORY.md` 按新库生成
- **AND** 包内带来的旧 `MEMORY.md` 不覆盖新生成的内容

### Requirement: 家目录隔离
系统 SHALL 支持 `LMR_HOME` 环境变量，用于整体指定家目录（数据目录、密钥文件、用户级配置的默认根）。未设置时行为与默认路径一致。

#### Scenario: 同机演练换机
- **GIVEN** 真实记忆位于默认家目录
- **WHEN** 以 `LMR_HOME=/tmp/新机` 执行导入与自检
- **THEN** 全过程只读写 `/tmp/新机` 下的数据、密钥与配置
- **AND** 真实家目录不被读取、不被修改

## ADDED Requirements

### Requirement: 换机演练
端到端测试 SHALL 覆盖「旧机导出 → 新机用真实命令行导入 → 检索命中 → 自检通过」全流程，且旧机与新机 MUST 使用互相隔离的家目录。

#### Scenario: 新机开箱可用
- **GIVEN** 旧机有工作类记忆、求职类记忆与一条可定位的外部引用
- **WHEN** 新机仅凭包与短码执行 `import`，随后执行 `recall` 与 `doctor`
- **THEN** 求职类条目不在新机
- **AND** 引用原文落在新机 `attachments/`
- **AND** `recall` 命中导入的条目
- **AND** `doctor` 无 `[FAIL]` 且退出码为 0

#### Scenario: 错误短码不动新机
- **GIVEN** 新机尚未导入任何数据
- **WHEN** 用错误短码执行导入
- **THEN** 命令以非零退出
- **AND** 新机数据目录内没有新增记忆文件
