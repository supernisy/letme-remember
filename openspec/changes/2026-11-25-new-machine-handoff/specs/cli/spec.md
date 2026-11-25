# CLI 规格增量 — 自检命令与导入收尾

## ADDED Requirements

### Requirement: 自检命令
CLI SHALL 提供 `doctor` 子命令，检查当前数据目录能否正常使用。检查项 SHALL 覆盖：数据目录可写、条目数、索引可读、检索可命中、加密库、根密钥、配置一致性、私有 git、迁移包、Python 版本。结果 SHALL 分为 `OK` / `WARN` / `FAIL` 三级；存在 `FAIL` 时退出码 SHALL 为 8。

`doctor` MUST NOT 初始化数据目录、MUST NOT 重建索引、MUST NOT 读写任何记忆正文。

#### Scenario: 健康库全绿
- **GIVEN** 数据目录已初始化且至少有一条记忆
- **WHEN** 执行 `doctor`
- **THEN** 输出各检查项均为 `[OK]`，退出码为 0

#### Scenario: 索引缺失判失败
- **GIVEN** 数据目录存在但 `.index/` 被删除
- **WHEN** 执行 `doctor`
- **THEN** 索引项为 `[FAIL]` 并提示 `python mem.py rebuild`，退出码为 8

#### Scenario: 无根密钥只提醒不判死
- **GIVEN** 新机刚导入、尚无根密钥
- **WHEN** 执行 `doctor`
- **THEN** 根密钥项为 `[WARN]` 并说明不影响读取，整体结论仍为可用，退出码为 0

#### Scenario: 未初始化不建目录
- **GIVEN** 指定的数据目录不存在
- **WHEN** 执行 `doctor --data-dir <不存在的路径>`
- **THEN** 报告数据目录未初始化，退出码为 8，且该目录 MUST NOT 被创建

#### Scenario: 机器可读输出
- **GIVEN** 需要由脚本判断健康状态
- **WHEN** 执行 `doctor --json`
- **THEN** 输出含 `ok`、`counts`、`checks` 的 JSON，每项含 `id`、`level`、`title`、`detail`、`hint`

### Requirement: 导入完成后的下一步
`import` 成功时 SHALL 在输出末尾给出三条可直接执行的后续命令：自检、试查、宿主接入。输出 SHALL 同时报告索引重建结果、配置合并项与审计提交结果。

#### Scenario: 导入后给出指引
- **GIVEN** 包已成功导入
- **WHEN** 命令结束
- **THEN** 输出含「下一步」段落与 `python mem.py doctor`、`python mem.py recall`、`python mem.py setup` 三行

## MODIFIED Requirements

### Requirement: 退出码
CLI SHALL 使用以下退出码：0 成功、2 参数或校验错误、3 未找到、4 内部错误、5 凭据错误、6 完整性错误、7 人工阻断未通过、8 环境自检未通过。

#### Scenario: 自检失败可被脚本识别
- **GIVEN** 某台机器的数据目录不可写
- **WHEN** 执行 `doctor`
- **THEN** 退出码为 8，且与完整性错误（6）可区分
