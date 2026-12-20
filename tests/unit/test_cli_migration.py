"""迁移相关 CLI（export / import / key-backup）行为测试。"""

from __future__ import annotations

import io
import json
import os
import tempfile
from contextlib import redirect_stderr, redirect_stdout
import unittest
from pathlib import Path
from unittest import mock

import pytest

from lmr import backup as backup_module
from lmr import cli, config, crypto
from tests.base import MemTestCase

pytestmark = pytest.mark.unit


class CliMigrationTest(MemTestCase):
    def setUp(self):
        super().setUp()
        if not crypto.available():
            raise unittest.SkipTest("未安装 cryptography，跳过加密用例")
        self.key_file = Path(self.tmp.name) / "backup.key"
        self.patch = mock.patch.object(backup_module, "KEY_FILE", self.key_file)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.root_key = crypto.ensure_key(self.key_file)
        self.migration = tempfile.TemporaryDirectory()
        self.addCleanup(self.migration.cleanup)
        os.environ[config.ENV_MIGRATION_DIR] = self.migration.name
        self.addCleanup(os.environ.pop, config.ENV_MIGRATION_DIR, None)

    def run_cli(self, *argv):
        return cli.main([str(a) for a in argv])

    def test_export_dry_run_exits_zero_and_writes_nothing(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        code = self.run_cli("export", "--dry-run", "--data-dir", self.tmp.name)
        self.assertEqual(code, 0)
        self.assertEqual(list(Path(self.migration.name).glob("packages/*")), [])

    def test_export_then_inspect_without_credential(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        self.assertEqual(self.run_cli("export", "--data-dir", self.tmp.name), 0)
        packages = list(Path(self.migration.name).glob("packages/*.lmrpkg"))
        self.assertEqual(len(packages), 1)
        self.assertEqual(self.run_cli("import", "--inspect", "--from", packages[0]), 0)

    def test_wrong_key_gives_integrity_exit_code(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        self.run_cli("export", "--data-dir", self.tmp.name)
        package = list(Path(self.migration.name).glob("packages/*.lmrpkg"))[0]
        target = tempfile.TemporaryDirectory()
        self.addCleanup(target.cleanup)
        code = self.run_cli("import", "--from", package, "--key=" + crypto.generate_key(),
                            "--no-index", "--data-dir", target.name)
        self.assertEqual(code, 6)  # EXIT_INTEGRITY

    def test_review_block_gives_blocked_exit_code(self):
        docs = Path(self.tmp.name) / "docs"
        docs.mkdir()
        body = "## 技术架构\n\n" + ("索引分两层，缓存可重建。" * 200) + \
               "\n\n## 待遇\n\n月薪 35 万，年薪 60 万，总包偏高，期权另算。\n"
        (docs / "高密度.md").write_text(body, encoding="utf-8")
        rules = Path(self.tmp.name) / "rules.json"
        rules.write_text(json.dumps({"search_roots": [str(docs)]}), encoding="utf-8")
        self.make(name="引用原文", abstract="检索架构说明", reason="见 高密度.md")
        code = self.run_cli("export", "--rules", rules, "--data-dir", self.tmp.name)
        self.assertEqual(code, 7)  # EXIT_BLOCKED

    def test_missing_credential_exits_validation(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        self.run_cli("export", "--data-dir", self.tmp.name)
        package = list(Path(self.migration.name).glob("packages/*.lmrpkg"))[0]
        target = tempfile.TemporaryDirectory()
        self.addCleanup(target.cleanup)
        self.assertEqual(self.run_cli("import", "--from", package, "--data-dir", target.name), 2)

    def test_grant_flow_through_cli(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        self.run_cli("export", "--grant-ttl", "72", "--data-dir", self.tmp.name)
        package = list(Path(self.migration.name).glob("packages/*.lmrpkg"))[0]
        ledger = json.loads((Path(self.migration.name) / "grants.json").read_text(encoding="utf-8"))
        pkg_id = list(ledger["packages"])[0]
        grant_fp = ledger["packages"][pkg_id]["grants"][0]["fingerprint"]
        self.assertEqual(len(grant_fp), 12)

        target = tempfile.TemporaryDirectory()
        self.addCleanup(target.cleanup)
        # 直接以根密钥验证导入路径可通（短码需人工读出，见导出输出）
        self.assertEqual(self.run_cli("import", "--from", package, "--key=" + self.root_key,
                                      "--no-index", "--data-dir", target.name), 0)
        self.assertEqual(len(list((Path(target.name) / "store").glob("*.md"))), 1)

    def test_key_backup_paper_contains_fingerprint_and_groups(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = cli.main(["key-backup", "--paper", "--data-dir", self.tmp.name])
        self.assertEqual(code, 0)
        text = buffer.getvalue()
        self.assertIn("根密钥指纹", text)
        self.assertIn("已生成的迁移包", text)
        # 分组显示：44 字符按每 4 字符一组，组间空格
        self.assertIn(" ".join([self.root_key[i:i + 4] for i in range(0, 8, 4)]), text)
        # 卡片上只出现分组形式，不出现可直接复制的整串
        self.assertNotIn(self.root_key, text)

    def test_key_backup_json_includes_fingerprint_only_once(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.assertEqual(cli.main(["key-backup", "--data-dir", self.tmp.name]), 0)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(len(payload["fingerprint"]), 12)
        self.assertEqual(payload["format"], "lmr-recovery/1")

    def test_key_backup_without_key_fails(self):
        # 删掉密钥后必须明确失败，而不是静默生成新密钥
        self.key_file.unlink()
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["key-backup", "--data-dir", self.tmp.name])
        self.assertEqual(code, 2)
        self.assertIn("无根密钥", err.getvalue())
        self.assertFalse(self.key_file.exists())
