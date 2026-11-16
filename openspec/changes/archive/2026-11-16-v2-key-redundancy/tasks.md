## 1. 密钥导出与校验命令

- [x] 1.1 在 `lmr/backup.py` 加 `export_key(paper)` / `verify_key(candidate)` / `_key_checksum` / `_key_groups`，verify：`python -m pytest tests/integration/test_backup.py -q` 通过
- [x] 1.2 在 `lmr/cli.py` 注册 `key-export` / `key-verify` 命令，verify：`python mem.py --help` 显示两命令且无 argparse 错误
- [x] 1.3 分组分隔符用空格（非连字符），避免与 urlsafe base64 密钥的 `-`/`_` 撞车，verify：真实密钥 `key-export --paper` 分组去空格后还原原文

## 2. 策略文档

- [x] 2.1 写 `docs/key-redundancy.md`：三档冗余 + 触发时机 + 验证步骤 + 边界注意，verify：文档可读、与 spec 红线一致（密钥不上云）

## 3. 测试与回归

- [x] 3.1 补 `KeyExportTest`（导出/校验/分组/无密钥报错），verify：`python -m pytest tests/integration/test_backup.py -q` 全绿
- [x] 3.2 跑全量 unit + integration 回归，verify：unit 86 passed + integration 128 passed 无回归
- [x] 3.3 跑 OpenSpec validate，verify：change 校验通过
