# cli Specification Delta

## ADDED Requirements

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
