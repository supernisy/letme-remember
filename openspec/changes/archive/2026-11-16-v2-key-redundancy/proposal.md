## Why

加密备份的设计是「本地加密、云端只存密文、密钥永不上云」（见 `backup` spec）。这个设计对，但制造了一个**全局唯一单点**：`backup.key`（Fernet 密钥）只有一份，存在本地 `~/.letme-remember/backup.key`，没有任何冗余。

后果是连锁的：密钥丢失 → 云端所有密文（`.enc`）永久解不开 → 记忆全丢；且 `llm_key` 明文写在 `data/config.json` 里、随 store 一起进密文包，密钥丢了这个 key 也取不回；更关键的是密钥和密文在同一块磁盘，真正的「双丢」= 同一物理介质一起没了。

README 里只有一句「请把 backup.key 离线备份到 U 盘或密码管理器」的口头提醒，没有可执行、可验证的落地机制。

## What Changes

- 新增 `key-export` 子命令：导出备份密钥供冗余存储，支持两种安全格式——结构化 JSON（存密码管理器/第二数字位置）与 `--paper` 人眼可读分组格式（打印/手抄到纸面），均附 12 位校验和。
- 新增 `key-verify` 子命令：校验抄写回来的密钥是否与本地一致，用校验和比对（不打印真实密钥），明确报告 `match` 与双方校验和。
- 新增策略文档 `docs/key-redundancy.md`：沉淀「三档冗余 + 触发时机 + 验证步骤」的操作清单。
- 密钥分组分隔符用**空格**而非连字符——Fernet 密钥是 urlsafe base64，字符集本身含 `-` 与 `_`，用 `-` 做分隔符会与密钥内容撞车、抄写无法区分。

## Capabilities

### Modified Capabilities

- `backup`: 新增「密钥冗余导出与校验」能力——把「密钥只存本地」补上「可导出冗余 + 抄写后可核对」的闭环，不改既有加密/上云/恢复行为。

## Impact

- 代码：`lmr/backup.py`（新增 `export_key` / `verify_key` / `_key_checksum` / `_key_groups`）、`lmr/cli.py`（注册 `key-export` / `key-verify` 两命令）。
- 文档：新增 `docs/key-redundancy.md`。
- 测试：`tests/integration/test_backup.py` 新增 `KeyExportTest`（7 个用例）。
- 数据：无迁移；不引入密码学依赖（复用 Fernet 密钥本身的可打印特性）。
- 依赖：无新增外部依赖。

## Non-goals

- 不做密钥托管 / 多设备自动分发——冗余靠用户自存（纸面/密码管理器/第二介质）。
- 不引入新加密层（如 passphrase 派生）——那是过度设计，Fernet 密钥本身即可抄写。
- 不改 `backup` / `backup-sync` / `restore` 的既有行为。
