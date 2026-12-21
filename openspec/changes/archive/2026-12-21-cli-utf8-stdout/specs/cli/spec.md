## ADDED Requirements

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
