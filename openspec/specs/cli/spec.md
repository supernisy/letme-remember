# cli Specification

## Purpose
定义宿主与人读写长期记忆时所依赖的命令行接口契约：有哪些操作、每个操作的输入输出与错误行为、读路径不得调用大模型的约束，以及中文查询必须可召回的底线。这是多宿主接入同一份记忆仓库时唯一需要遵守的外部接口。

## Requirements

### Requirement: 命令行操作集

系统 SHALL 提供 `record`、`recall`、`show`、`invalidate`、`rebuild`、`list` 六个基础操作，并新增 `setup`、`queue`、`backup`、`restore`、`serve`、`serve-shutdown` 六个操作；每个操作 SHALL 自带 `--help` 说明，且成功时 SHALL 以退出码 0 结束。

#### Scenario: 宿主调用任一操作

- **WHEN** 宿主以合法参数调用任一已定义操作
- **THEN** 系统 SHALL 在标准输出返回该操作的结果并以退出码 0 结束

#### Scenario: 调用不存在的操作

- **WHEN** 调用一个未定义的操作名
- **THEN** 系统 SHALL 返回明确的非零退出码，并在标准错误列出可用操作

### Requirement: 写入操作的可观察行为

`record` SHALL 接收一条候选记忆（含结论、类型、理由与来源），通过校验后写入真相源并返回该条目的定位标识；未通过校验的内容 SHALL 一个字节都不写入真相源。

#### Scenario: 合法候选写入成功

- **WHEN** 提交一条通过全部校验的候选记忆
- **THEN** 系统 SHALL 写入一条记忆文件、返回其定位标识，并产生一条可定位的审计提交

#### Scenario: 非法候选被拒

- **WHEN** 提交缺少必填字段、日期非法或含凭据形状未打码的候选
- **THEN** 系统 SHALL 拒绝写入、返回非零退出码、在标准错误说明原因，且真相源不发生任何变化

### Requirement: 检索操作的可观察行为

`recall` SHALL 接收查询词与可选筛选条件（类型、时间、标签），返回按「相关度 × 权重 × 新鲜度」排序的条目摘要列表；默认 SHALL 过滤已失效条目；提供 `--as-of 日期` 时 SHALL 返回该时点成立的条目。对中文查询，系统 SHALL 支持两字及以上的词召回，且 SHALL NOT 因分词器限制出现整句无法命中的情况。读路径 SHALL 不调用任何大模型，也不依赖网络。

#### Scenario: 按关键词检索

- **WHEN** 输入一个查询词
- **THEN** 系统 SHALL 返回相关条目的摘要与定位标识，按分数从高到低排列，且全程零模型调用

#### Scenario: 按历史时点检索

- **WHEN** 输入 `--as-of` 指定一个过去的日期
- **THEN** 系统 SHALL 只返回在该日期成立的条目，包含后来已失效的条目

#### Scenario: 中文短词检索

- **WHEN** 输入一个两字中文词，且该词出现在某条记忆正文中
- **THEN** 系统 SHALL 返回该条记忆，不得因中文分词限制而零命中

#### Scenario: 分词依赖缺失时仍可检索

- **WHEN** 中文分词依赖未安装
- **THEN** 系统 SHALL 自动降级到内置分词与子串兜底，检索仍返回结果，不得报错中断

### Requirement: 查看正文与索引目录

`show` SHALL 按定位标识读回一条记忆的完整正文，调用方 SHALL 无需知道文件名；`list` SHALL 输出索引目录中的一句话摘要列表。

#### Scenario: 按定位标识读正文

- **WHEN** 用 `recall` 或 `list` 返回的定位标识调用 `show`
- **THEN** 系统 SHALL 返回该条记忆的完整正文（含结论与理由）

### Requirement: 失效与索引重建

`invalidate` SHALL 标记条目失效并写入取代关系，SHALL 不物理删除任何文件；`rebuild` SHALL 从真相源重建索引，且 SHALL 保证索引目录被删除后知识零丢失、重复重建结果一致。

#### Scenario: 标记失效

- **WHEN** 对某条记忆执行 `invalidate`
- **THEN** 系统 SHALL 在该条目写入失效时间与取代关系、保留原文件，且默认检索不再返回它

#### Scenario: 删除索引后重建

- **WHEN** 索引目录被删除后执行 `rebuild`
- **THEN** 系统 SHALL 从真相源重建索引，且重建前后的检索结果一致

### Requirement: 错误与退出行为

所有操作 SHALL 用退出码区分成功、校验失败、未找到与内部错误四类结果，错误信息 SHALL 只写到标准错误，且 SHALL 不含任何凭据或记忆正文。

#### Scenario: 四类结果可区分

- **WHEN** 分别触发成功、校验失败、目标不存在、内部错误
- **THEN** 系统 SHALL 返回四个互不相同的退出码，并在标准错误给出可读的原因

### Requirement: 写入可撤销

每次成功写入 SHALL 在私有数据目录的 git 历史中产生一条可定位的提交，任何一方 SHALL 能用标准 git 操作撤销该次写入，撤销后真相源 SHALL 回到写入前的状态。

#### Scenario: 撤销一次写入

- **WHEN** 对最近一次成功写入的提交执行撤销
- **THEN** 系统 SHALL 使真相源恢复到写入前，且不残留该条记忆的索引

### Requirement: 宿主安装操作

`setup` SHALL 接收宿主名，把对应适配器注册到该宿主的事件配置中，使会话边界自动触发记忆读写；重复安装 SHALL 幂等。

#### Scenario: 安装到指定宿主

- **WHEN** 执行 `setup --host workbuddy`
- **THEN** 系统 SHALL 生成 WorkBuddy 适配器并写入其 hook 配置，会话边界自动触发注入与蒸馏

#### Scenario: 重复安装幂等

- **WHEN** 对同一宿主重复执行 `setup`
- **THEN** 系统 SHALL 幂等处理，不产生重复的 hook 注册

### Requirement: 待审队列操作

`queue` SHALL 支持查看待审候选清单、批准、驳回三类子操作，操作 SHALL 记录可审计日志。

#### Scenario: 查看待审清单

- **WHEN** 执行 `queue list`
- **THEN** 系统 SHALL 列出所有 pending 候选的摘要，供用户批量审批

#### Scenario: 批准与驳回

- **WHEN** 执行 `queue approve <id>` 或 `queue reject <id>`
- **THEN** 系统 SHALL 分别把候选写入真相源或丢弃，并记录审计日志

### Requirement: 备份与恢复操作

`backup` SHALL 加密数据目录并同步到云端目标；`restore` SHALL 用本地密钥解密密文并恢复数据目录；两者在未配置时 SHALL 返回明确的未配置提示。

#### Scenario: 执行备份

- **WHEN** 执行 `backup` 且已配置加密工具与云端目标
- **THEN** 系统 SHALL 在本地加密后同步密文到云端，返回成功

#### Scenario: 未配置时提示

- **WHEN** 执行 `backup` 但未配置加密或云端目标
- **THEN** 系统 SHALL 返回明确的「未配置」提示，SHALL NOT 报内部错误中断

### Requirement: 常驻服务操作

`serve` SHALL 启动常驻召回服务（模型只加载一次、监听本机回环端口、空闲超时自退）；`serve-shutdown` SHALL 通知服务退出，服务未运行时 SHALL 静默成功。

#### Scenario: 启动常驻服务

- **WHEN** 执行 `serve`
- **THEN** 系统 SHALL 离线加载向量模型后监听本机端口，检索请求毫秒级返回

#### Scenario: 重复启动幂等

- **WHEN** 已有服务实例运行时再次执行 `serve`
- **THEN** 系统 SHALL 检测端口占用并静默跳过，SHALL NOT 报错或产生冲突

#### Scenario: 关闭服务

- **WHEN** 执行 `serve-shutdown`
- **THEN** 系统 SHALL 通知服务退出；服务未运行时 SHALL 静默成功、退出码 0

### Requirement: 预处理操作

`import-preprocess` SHALL 扫描指定源（文件或目录），逐条产出候选卡片（写暂存区）与脱敏报告；操作 SHALL 只读源文件、SHALL NOT 落库。

#### Scenario: 扫描源产出卡片与报告

- **WHEN** 执行 `import-preprocess --source <dir|file> [--source-category <cat>] [--batch <id>]`
- **THEN** 系统 SHALL 只读扫描源，产出候选卡片（写暂存区）与脱敏报告，SHALL NOT 写真相源

#### Scenario: 空源正常返回

- **WHEN** 源目录无文件或暂存区为空
- **THEN** 系统 SHALL 正常返回空结果，退出码 0，SHALL NOT 报错

### Requirement: 编辑命令

系统 SHALL 提供 CLI 编辑命令，支持进入编辑模式、修改记忆字段、预览效果、退出存档。

#### Scenario: 编辑进入

- **WHEN** 用户执行 `mem.py edit --id <id>`
- **THEN** 系统 SHALL 自动保存 initial snapshot 并进入交互式编辑提示

#### Scenario: 编辑字段

- **WHEN** 在编辑模式下执行 `set conclusion "新结论"`
- **THEN** 系统 SHALL 暂存该修改，不落盘

#### Scenario: 预览效果

- **WHEN** 在编辑模式下执行 `preview "查询词"`
- **THEN** 系统 SHALL 用暂存值跑 recall，返回 Top-5 + 分值分解

#### Scenario: 退出存档

- **WHEN** 在编辑模式下执行 `save`
- **THEN** 系统 SHALL 写入最终版本并留档 final snapshot

### Requirement: 归档与解归档命令

系统 SHALL 提供 archive / unarchive CLI 命令。

#### Scenario: 归档

- **WHEN** 用户执行 `mem.py archive --id <id>`
- **THEN** 该记忆从 store 移到 archive，frontmatter 加 archived=true

#### Scenario: 解归档

- **WHEN** 用户执行 `mem.py unarchive --id <id>`
- **THEN** 该记忆从 archive 移回 store，去掉 archived 标记

### Requirement: 软删除命令

系统 SHALL 提供 soft-delete 命令替代 purge，purge 保留但引导至软删除。

#### Scenario: 软删除

- **WHEN** 用户执行 `mem.py soft-delete --id <id>`
- **THEN** 系统 SHALL 在 frontmatter 设 deleted=true，不物理删除文件

#### Scenario: purge 引导

- **WHEN** 用户执行 `mem.py purge --id <id>`
- **THEN** 系统 SHALL 输出提示「purge 已不推荐，建议使用 soft-delete。确认物理删除？[y/N]」
- **AND** 仅当用户确认 y 时才物理删除

### Requirement: 回退命令

系统 SHALL 提供 rollback 命令从备份恢复。

#### Scenario: 回退

- **WHEN** 用户执行 `mem.py rollback --id <id>`
- **THEN** 系统 SHALL 从 staging/backups/ 恢复该 ID 的最新一版备份
- **AND** 恢复后该条记忆回到该备份时刻的状态

### Requirement: 批量运维命令

系统 SHALL 提供批量归档、批量解归档、批量改类型命令。

#### Scenario: 批量归档

- **WHEN** 用户执行 `mem.py batch-archive --ids <id1> <id2> ...`
- **THEN** 系统 SHALL 操作前 snapshot tar，逐条归档，逐条报错
- **AND** 返回成功/失败计数

#### Scenario: 批量回退

- **WHEN** 用户执行 `mem.py batch-rollback --batch-id <id>`
- **THEN** 系统 SHALL 从 snapshot tar 恢复该批量操作前的状态

### Requirement: 纯读召回

`recall` SHALL 支持纯读模式：命令行 `--readonly`、环境变量 `LMR_READONLY=1` 时 MUST 以只读方式打开索引，跳过索引同步，不写访问计数、不提交任何写操作；环境变量 `LMR_SKIP_ACCESS_LOG=1` 时 MAY 正常同步索引，但 MUST NOT 写访问计数。只读模式下索引不存在时 SHALL 返回明确的内部错误提示，而不得隐式创建或修改索引。

#### Scenario: `--readonly` 不产生任何写入

- **WHEN** 用户以 `recall <查询词> --readonly` 检索
- **THEN** 系统 SHALL 只读打开索引并返回结果，访问计数表不变，索引文件不被修改

#### Scenario: 跳过访问计数但允许同步

- **WHEN** 环境变量 `LMR_SKIP_ACCESS_LOG=1` 且执行普通 `recall`
- **THEN** 系统 SHALL 正常同步并返回结果，但访问计数表不发生任何变化

#### Scenario: 只读且索引缺失

- **WHEN** 索引尚未建立且以 `--readonly` 检索
- **THEN** 系统 SHALL 返回非零退出码与可读错误信息（提示先运行 `rebuild`），不得写盘

### Requirement: 召回结果携带来源宿主与路径

`recall` 返回的每条结果 SHALL 包含 `host` 与 `path` 字段，使调用方无需回读 store 文件即可知道条目来源宿主与落盘位置。

#### Scenario: 结果含宿主与路径

- **WHEN** 写入一条 `host=dsh` 的记忆后执行 `recall`
- **THEN** 返回结果对应条目 SHALL 含 `host: "dsh"` 与以数据目录 store 开头的 `path`

### Requirement: 写入宿主标签与类型口径

`record` SHALL 接受 `--host <宿主标签>`，并将其归一化后写入条目的 `host` 字段；`--type` 的帮助文本 SHALL 描述 CoALA 三类（`semantic` / `episodic` / `procedural`），且保持对旧类型名的兼容归并。

#### Scenario: 记录显式宿主

- **WHEN** 执行 `record --host dsh ...`
- **THEN** 落盘条目 frontmatter 的 `host` SHALL 为归一化后的 `dsh`

#### Scenario: 类型帮助不再过期

- **WHEN** 查看 `record --help`
- **THEN** 帮助文本 SHALL 提及 `semantic`、`episodic`、`procedural`，且不再出现「9 类」

### Requirement: 重复与噪音预检命令

系统 SHALL 提供只读命令 `check-duplicate --abstract <摘要> [--conclusion <结论>] [--limit N]`：对运行时噪音形状与库内相似条目做检查，输出是否阻断及撞车条目（含 `id`、`host`、`similarity`、`level`），全程不写盘。

#### Scenario: 撞车条目被识别

- **WHEN** 库内已有摘要「采用纯文本文件作为唯一真相源」且对高度相似摘要执行 `check-duplicate`
- **THEN** 输出 SHALL 标记 `blocked=true` 并列出撞车条目的 `id`、`host` 与相似度

#### Scenario: 噪音形状直接阻断

- **WHEN** 摘要或结论命中运行时噪音形状（如端口、沙箱策略、凭据）
- **THEN** 输出 SHALL 给出命中的噪音规则序号且 `blocked=true`

#### Scenario: 检查不改变库

- **WHEN** 执行 `check-duplicate`
- **THEN** store 文件数、索引访问计数与 git 历史 SHALL 均不发生变化

### Requirement: doctor 活跃条目计数排除软删除条目

`doctor` 的「条目」检查 SHALL 只把 `deleted: true` 之外的 store 文件计为活跃条目，与索引 `live` 口径（`archived=0 AND deleted=0`）一致；frontmatter 解析失败的文件 SHALL 仍计为活跃，不得据此静默跳过。

#### Scenario: 存在软删除条目时不误报索引漂移

- **WHEN** store 中存在 `deleted: true` 的条目且索引与之同步
- **THEN** `entries` 检查的活跃条目数 SHALL 不含该条目
- **AND** `index` 检查 SHALL 为 `OK`，不得提示「与文件数不一致」或要求 `rebuild`

#### Scenario: 索引真的缺少条目时仍然报警

- **WHEN** 索引行数与活跃文件数不一致（真实漂移）
- **THEN** `index` 检查 SHALL 保持 `WARN` 并提示 `rebuild`

### Requirement: 标准输出与错误输出恒为 UTF-8

`mem.py` 的全部命令 SHALL 以 UTF-8 编码写出 stdout 与 stderr，且 MUST NOT 依赖调用方进程的
locale、控制台代码页或 `PYTHONUTF8` / `PYTHONIOENCODING` 环境变量。非 ASCII 内容（中文条目名、
摘要、正文）在管道重定向下 MUST 可被调用方按 UTF-8 无损解码；无法编码的码位 SHALL 以替换字符
降级而非抛出编码异常。

#### Scenario: GBK 控制台下写中文条目

- **WHEN** 调用方在未设置 `PYTHONUTF8`、且子进程 `PYTHONIOENCODING=gbk` 的环境中执行
  `mem.py record --name 编码探针 --abstract 中文摘要 ...`
- **THEN** stdout 字节 SHALL 能被 UTF-8 无损解码为合法 JSON
- **AND** 返回的 `id` SHALL 原样含中文，与写入值一致
- **AND** 后续 `mem.py show <该 id>` SHALL 以退出码 0 读回该条目正文

#### Scenario: 管道读取召回结果

- **WHEN** 宿主以子进程方式执行 `mem.py recall "<中文查询>" --limit 5` 并按 UTF-8 解码 stdout
- **THEN** 每条结果的 `abstract` MUST NOT 出现 U+FFFD 替换字符
- **AND** 输出 JSON 字段集合 SHALL 保持既有契约（含 `id` / `abstract` / `host` / `path`）

#### Scenario: 错误信息同样走 UTF-8

- **WHEN** 命令以非 ASCII 内容报错并写入 stderr
- **THEN** stderr SHALL 按 UTF-8 编码写出
- **AND** 退出码 SHALL 维持既有语义不变（0 / 3 未找到 / 4 校验 / 8 内部错误）

#### Scenario: 以库形式导入不改变宿主进程流

- **WHEN** 进程仅 `import lmr.cli` 而未调用 `main()`
- **THEN** 该进程 SHALL NOT 被重配置 stdout / stderr 编码

### Requirement: 记忆文件落盘恒为 UTF-8

引擎写入库目录（`store` / `archive` / staging / 索引源文件）的全部 frontmatter 与 JSON 文本
SHALL 以 UTF-8 编码落盘，MUST NOT 依赖宿主进程的 locale、ANSI 代码页或 `PYTHONUTF8` /
`PYTHONIOENCODING` 环境变量。写入口与读入口（`read_text(encoding="utf-8")`、`index.sync()`）
MUST 使用同一编码，使任一条记录写入后 SHALL 能被原样读回；frontmatter 写盘 MUST 收敛到
`frontmatter.write_file` 单一入口。

#### Scenario: GBK 环境下写回条目不损坏数据

- **WHEN** 调用方在未设置 `PYTHONUTF8`、且子进程 `PYTHONIOENCODING=gbk` 的环境中依次执行
  `record`、`archive`、`unarchive`、`soft-delete`
- **THEN** 库目录下每个 `.md` / `.json` / `.jsonl` 文件的字节 SHALL 可被 UTF-8 无损解码
- **AND** 中文正文 SHALL 以 UTF-8 原样存在于磁盘，MUST NOT 出现 GBK 字节序列
- **AND** 紧随其后的 `index.sync()` MUST NOT 抛出 `UnicodeDecodeError`

#### Scenario: 读写编码对称

- **WHEN** 任一命令读回既有条目、修改 frontmatter 字段后再次写盘
- **THEN** 该文件 SHALL 仍被 `read_text(encoding="utf-8")` 成功解析
- **AND** 未修改的正文字段 MUST NOT 因写回而发生任何字节级变形
