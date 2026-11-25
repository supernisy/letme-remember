# CLI 规格增量 — 迁移与密钥子命令

## ADDED Requirements

### Requirement: 导出命令
CLI SHALL 提供 `export` 子命令，用于生成迁移包。参数 SHALL 至少支持：`--profile`（筛选档位）、`--rules`（规则文件）、`--dry-run`（只出报告不产包）、`--grant-ttl`（一次性钥匙有效期）、`--out`（输出路径）、`--force`（跳过人工复核阻断）、`--rotate`（重新生成包密钥）。`--dry-run` MUST NOT 写入任何包文件或修改数据目录。

#### Scenario: dry-run 不产包
- **GIVEN** 用户只想确认会带走哪些内容
- **WHEN** 执行 `export --dry-run`
- **THEN** 终端输出入包条目数、排除条目数、分档统计与断链清单，磁盘不新增包文件

#### Scenario: 成功后给出短码与指纹
- **GIVEN** 复核已通过
- **WHEN** 执行 `export --profile work --grant-ttl 72h`
- **THEN** 生成包文件，并输出一次性钥匙（分组显示）、过期时间与根密钥指纹

#### Scenario: 未复核时阻断
- **GIVEN** 存在未复核的抽取件
- **WHEN** 执行 `export` 且未指定 `--force`
- **THEN** 命令以非零退出并列出待复核文件

### Requirement: 导入命令
CLI SHALL 提供 `import` 子命令。参数 SHALL 至少支持：`--from`（包路径）、`--grant`（一次性钥匙）、`--key`（根密钥）、`--inspect`（只读头部）、`--no-host`（跳过宿主接入）、`--dry-run`。当同时未提供 `--grant` 与 `--key` 时，命令 SHALL 报错并说明两条可用路径。

#### Scenario: 两种凭据二选一
- **GIVEN** 新机已取得包文件
- **WHEN** 执行 `import --from <包>` 且未给凭据
- **THEN** 命令报错，提示用一次性钥匙或根密钥

#### Scenario: inspect 不需要凭据
- **GIVEN** 包尚未解密
- **WHEN** 执行 `import --inspect <包>`
- **THEN** 输出规模信息并成功退出

#### Scenario: 跳过宿主接入
- **GIVEN** 新机宿主未确定
- **WHEN** 执行 `import --from <包> --grant <短码> --no-host`
- **THEN** 数据导入完成，宿主接入步骤被跳过且不报错

### Requirement: 密钥恢复卡命令
CLI SHALL 提供 `key-backup` 子命令，输出含分组根密钥、指纹与包清单的恢复卡；SHALL 支持 `--paper` 输出便于抄写与打印的纯文本形态。命令 MUST NOT 将恢复卡写入数据目录以外的项目路径或任何仓库。

#### Scenario: 纸质形态可抄写
- **GIVEN** 本机存在根密钥
- **WHEN** 执行 `key-backup --paper`
- **THEN** 输出按固定字符数分组、带指纹的纯文本，可直接打印

#### Scenario: 无密钥时明确失败
- **GIVEN** 本机尚无根密钥
- **WHEN** 执行 `key-backup`
- **THEN** 命令失败并说明需先生成密钥，不静默生成新密钥

### Requirement: 退出码语义
`export` 与 `import` SHALL 使用非零退出码表达失败，且至少区分：凭据无效（含过期、已消耗、锁定）、完整性校验失败、待人工确认阻断。`--dry-run` 在无阻断项时 SHALL 以 0 退出。

#### Scenario: 凭据无效与校验失败可区分
- **GIVEN** 一次失败的导入
- **WHEN** 查看退出码
- **THEN** 凭据类失败与完整性类失败的退出码不同，可被脚本区分
