## ADDED Requirements

### Requirement: 密钥冗余导出

系统 SHALL 提供把备份密钥（`backup.key`）导出为可冗余存储格式的能力，弥补「密钥只存本地、无冗余」的单点风险。导出 SHALL 附带校验和，便于抄写后核对。

#### Scenario: 导出结构化格式

- **WHEN** 执行密钥导出（默认非 paper 模式）
- **THEN** 系统 SHALL 输出包含密钥原文与校验和的结构化结果，供存入密码管理器或第二数字位置
- **AND** 本地无密钥时 SHALL 明确报错（提示先执行 backup 生成），不得静默产出

#### Scenario: 导出纸面分组格式

- **WHEN** 以 paper 模式执行密钥导出
- **THEN** 系统 SHALL 把密钥按每 4 字符一组、以空格分隔输出，便于人眼抄写到纸面
- **AND** 分组分隔符 SHALL 用空格而非连字符，避免与 urlsafe base64 密钥本身的 `-`/`_` 字符混淆

#### Scenario: 校验和不泄露密钥

- **WHEN** 导出密钥时附带的校验和
- **THEN** 校验和 SHALL 是密钥的哈希前缀（如 sha256 前 12 位），SHALL NOT 由校验和反推密钥原文

### Requirement: 密钥抄写校验

系统 SHALL 提供校验「抄写回来的密钥」是否与本地一致的命令，用校验和比对，防止抄错一字导致备份白做。

#### Scenario: 一致时确认

- **WHEN** 用户把抄写回来的密钥喂给校验命令且与本地一致
- **THEN** 系统 SHALL 返回 match=true 与校验和，确认冗余副本有效

#### Scenario: 不一致时报差异

- **WHEN** 抄写回来的密钥与本地不一致
- **THEN** 系统 SHALL 返回 match=false，并给出本地与输入两方的校验和供人工比对
- **AND** SHALL NOT 打印真实密钥原文

#### Scenario: 分组格式可被识别

- **WHEN** 校验输入是带空格分组或带连字符的密钥格式
- **THEN** 系统 SHALL 去除空白后比对，SHALL NOT 误删密钥本身的 `-`/`_` 字符
