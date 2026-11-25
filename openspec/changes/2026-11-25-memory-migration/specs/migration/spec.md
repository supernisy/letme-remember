# 迁移包规格 — 筛选、加密与跨机导入

## ADDED Requirements

### Requirement: 内容边界筛选
`export` SHALL 按可复核规则把记忆分为「工作类」与「求职类」，求职类 MUST NOT 进入迁移包。筛选规则 SHALL 以配置文件表达并可被 `--rules` 覆盖。当条目同时命中两侧特征（候选类但摘要含任职公司名等），系统 SHALL 将其列入待人工确认清单，不得仅凭自动判定归入任一侧。

#### Scenario: 求职类被排除
- **GIVEN** 库内存在摘要含「面试复盘」「薪资」「offer」的记忆
- **WHEN** 执行 `export --profile work --dry-run`
- **THEN** 报告中的入包条目数为工作类数量，且求职类条目出现在「被排除」清单中

#### Scenario: 边界条目需人工确认
- **GIVEN** 某条记忆摘要为「某公司终面核查」但 `type` 为 `knowledge`
- **WHEN** 执行 `export --profile work`
- **THEN** 该条出现在待确认清单，未确认前不进入包体

### Requirement: 引用闭包收集与分档处理
`export` SHALL 解析记忆正文中的外部文档引用并尝试定位原文。每个引用 MUST 被归入且仅归入一档：`inline`（直接带入）、`excerpt`（章节抽取）、`broken`（标记断链）。定位失败的引用 SHALL 记为 `broken`。分档结果 MUST 写入清单，导入后可由 `show` 或 GUI 查询。

#### Scenario: 断链被记录而非静默丢失
- **GIVEN** 一条记忆正文引用 `job-search/02-复盘.md`，该文件不在可定位范围
- **WHEN** 执行 `export`
- **THEN** 清单 `refs.json` 中该引用标记为 `broken`，且入包记忆正文保持原文不变

#### Scenario: 干净原文直接带入
- **GIVEN** 被引用原文不含薪资、offer、面试语境关键词
- **WHEN** 执行 `export`
- **THEN** 该原文整篇进入包内 `attachments/`，分档为 `inline`

### Requirement: 章节抽取与敏感段剔除
对分档为 `excerpt` 的原文，`export` SHALL 按二级标题选取知识类章节，并在章节内按段落剔除含薪资、职级、offer 数额的段落。抽取件 SHALL 写入 `attachments/` 且文件名带 `.excerpt.md` 后缀。抽取件 MUST 经人工复核后才允许入包；未复核的抽取件 SHALL 使 `export` 在非 `--force` 情况下终止。

#### Scenario: 抽取件需复核
- **GIVEN** 某原文知识章节占比超过阈值且含薪资段落
- **WHEN** 首次执行 `export`
- **THEN** 生成抽取件与复核清单，命令在提示复核后退出且未生成最终包

#### Scenario: 正文不被改写
- **GIVEN** 任何引用被分档为 `excerpt` 或 `broken`
- **WHEN** 执行 `export`
- **THEN** 源记忆文件字节不变

### Requirement: 包结构与明文头
迁移包 SHALL 为单文件，依次包含：格式标识行、明文头、密钥段、密文体。明文头 MUST 含包标识、生成时间、条目数、字节数与内容指纹，且 MUST NOT 含任何记忆标题、摘要或正文片段。密文体 SHALL 为对整个归档的对称加密结果。

#### Scenario: 不解密即可审阅规模
- **GIVEN** 一个已生成的迁移包
- **WHEN** 执行 `import --inspect <包>`
- **THEN** 输出条目数、生成时间与指纹，全程不要求提供任何密钥

#### Scenario: 明文头不含内容
- **GIVEN** 一个已生成的迁移包
- **WHEN** 读取其明文头与密钥段
- **THEN** 仅出现计数、时间、指纹与加密后的密钥材料，不出现任何记忆文本

### Requirement: 三层密钥与一次性钥匙
加密 SHALL 采用三层信封：根密钥包封包密钥，包密钥加密内容；一次性钥匙 SHALL 仅用于经密钥派生后解开封装的包密钥。一次性钥匙 MUST 满足：字符集排除易混字符、以分组形式显示、带过期时间、解封成功后在新机标记为已消耗。过期或已消耗的钥匙 SHALL 被拒绝，且拒绝信息 MUST 指回重新签发路径。

#### Scenario: 短码在有效期内可用
- **GIVEN** 旧机签发短码并给出 72 小时有效期
- **WHEN** 新机在有效期内执行 `import --grant <短码>`
- **THEN** 解封成功，且新机记录该短码已消耗

#### Scenario: 过期短码被拒
- **GIVEN** 短码已超过其 `expiry`
- **WHEN** 执行 `import --grant <短码>`
- **THEN** 命令失败并提示回旧机重签，且不写入任何数据

#### Scenario: 短码重复使用被拒
- **GIVEN** 同一包同一短码已在本机成功解封一次
- **WHEN** 再次执行 `import --grant <同一短码>`
- **THEN** 命令失败并提示该短码已消耗

#### Scenario: 根密钥绕过短码
- **GIVEN** 短码已过期
- **WHEN** 执行 `import --key <根密钥>`
- **THEN** 解封成功

### Requirement: 短码失败锁定
使用一次性钥匙连续失败达到阈值后，系统 SHALL 锁定该包在本机的短码通道，并要求改用根密钥。锁定 MUST 在该包成功以根密钥解封后解除。

#### Scenario: 连续失败锁定
- **GIVEN** 某包在本机短码尝试已连续失败达到阈值
- **WHEN** 再次提交任意短码
- **THEN** 命令直接拒绝并提示改用根密钥，不再执行派生

### Requirement: 导入的原子性与改写
`import` SHALL 先解包到临时目录，完成指纹校验、条目计数核对、路径改写与来源字段改写后才替换目标数据目录。任一步失败 MUST 保持既有数据目录不变。来源字段 SHALL 改写为新机标识，原机标识 MUST 保留在可追溯字段中。

#### Scenario: 校验失败不破坏现状
- **GIVEN** 新机已有数据目录，包指纹与其头部声明不一致
- **WHEN** 执行 `import`
- **THEN** 命令失败，既有数据目录内容不变

#### Scenario: 来源字段改写
- **GIVEN** 入包记忆的来源字段为旧机标识
- **WHEN** 导入完成
- **THEN** 当前来源为新机标识，旧机标识仍可查询

### Requirement: 密钥恢复卡
系统 SHALL 提供密钥恢复卡输出，内容含分组显示的根密钥、其校验指纹与包清单。恢复卡 MUST NOT 被写入任何仓库或迁移包。系统 SHALL 支持对回抄的密钥做指纹比对，比对 MUST NOT 回显真实密钥。

#### Scenario: 恢复卡可核对
- **GIVEN** 用户已抄写恢复卡上的分组密钥
- **WHEN** 执行密钥校验并粘贴抄写内容
- **THEN** 返回一致或不一致及两侧指纹，不回显密钥本身

#### Scenario: 恢复卡不入仓库
- **GIVEN** 一次完整的导出与发布流程
- **WHEN** 检查仓库与包内容
- **THEN** 均不含根密钥明文、短码或恢复卡文件
