"""迁移包格式与导出（lmr.migrate_pack）单元测试。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

from lmr import backup as backup_module
from lmr import config
from lmr import crypto, keys, migrate, migrate_pack
from lmr.errors import BlockedError, IntegrityError, ValidationError
from tests.base import MemTestCase

pytestmark = pytest.mark.unit


def _require_crypto():
    if not crypto.available():
        raise unittest.SkipTest("未安装 cryptography，跳过加密用例")


KNOWLEDGE_DOC = """# 原文

## 技术架构

""" + ("索引分两层，缓存层可重建，原始层只追加不覆盖。" * 80) + """

## 待遇

月薪 35 万，年薪 60 万，总包偏高，期权另算，股票另算，职级 P7。
"""


class PackageFormatTest(unittest.TestCase):
    def setUp(self):
        _require_crypto()
        self.root = crypto.generate_key()
        self.pkg = crypto.generate_key()
        self.payload = migrate_pack.build_payload({"store/a.md": b"hello"})

    def _build(self, grant=None):
        header = {"package_id": "pkg-test", "created": "2026-11-25T11:00:00+08:00",
                  "items": 1, "profile": "work"}
        with mock.patch.object(migrate_pack, "_root_key", return_value=self.root):
            return migrate_pack.build_package(self.payload, self.pkg, header, grant)

    def test_roundtrip_with_root_key(self):
        data = self._build()
        pkg = migrate_pack.read_package(self._write(data))
        self.assertEqual(pkg["header"]["items"], 1)
        self.assertEqual(migrate_pack.open_payload(pkg, root_key=self.root), self.payload)

    def test_wrong_root_key_rejected(self):
        data = self._build()
        pkg = migrate_pack.read_package(self._write(data))
        with self.assertRaises(IntegrityError):
            migrate_pack.open_payload(pkg, root_key=crypto.generate_key())

    def test_tampered_body_rejected(self):
        data = self._build()
        raw = bytearray(data)
        raw[-8] = ord("A") if raw[-8] != ord("A") else ord("B")
        pkg = migrate_pack.read_package(self._write(bytes(raw)))
        with self.assertRaises(IntegrityError):
            migrate_pack.open_payload(pkg, root_key=self.root)

    def test_missing_magic_rejected(self):
        path = Path(self._tmp()) / "bad.lmrpkg"
        path.write_bytes(b"NOTAPKG\n{}\n{}\nxxx")
        with self.assertRaises(ValidationError):
            migrate_pack.read_package(path)

    def test_grant_opens_package(self):
        grant, code = keys.make_grant(self.pkg)
        data = self._build(grant)
        pkg = migrate_pack.read_package(self._write(data))
        self.assertEqual(migrate_pack.open_payload(pkg, grant_code=code), self.payload)
        self.assertEqual(migrate_pack.open_payload(pkg, root_key=self.root), self.payload)

    def test_no_credential_rejected(self):
        pkg = migrate_pack.read_package(self._write(self._build()))
        with self.assertRaises(ValidationError):
            migrate_pack.open_payload(pkg)

    def test_payload_rejects_path_traversal(self):
        with self.assertRaises(ValidationError):
            migrate_pack.build_payload({"../evil.md": b"x"})

    def _tmp(self):
        import tempfile
        if not hasattr(self, "_dir"):
            self._dir = tempfile.TemporaryDirectory()
            self.addCleanup(self._dir.cleanup)
        return self._dir.name

    def _write(self, data: bytes) -> Path:
        path = Path(self._tmp()) / "pkg.lmrpkg"
        path.write_bytes(data)
        return path


class ExportTest(MemTestCase):
    def setUp(self):
        super().setUp()
        _require_crypto()
        self.key_file = Path(self.tmp.name) / "backup.key"
        self.patch = mock.patch.object(backup_module, "KEY_FILE", self.key_file)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        # 迁移产物目录独立于数据目录，避免用例之间互相污染。
        self.migration_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.migration_tmp.cleanup)
        self.migration = Path(self.migration_tmp.name)
        os.environ[config.ENV_MIGRATION_DIR] = str(self.migration)
        self.addCleanup(os.environ.pop, config.ENV_MIGRATION_DIR, None)
        self.root_key = crypto.ensure_key(self.key_file)

    def _rules(self, roots):
        path = Path(self.tmp.name) / "rules.json"
        path.write_text(json.dumps({"search_roots": [str(r) for r in roots]}), encoding="utf-8")
        return path

    def test_dry_run_writes_nothing(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        report = migrate_pack.run_export(self.paths, dry_run=True)
        self.assertTrue(report["dry_run"])
        self.assertEqual(report["plan"]["counts"]["included"], 1)
        self.assertFalse(migrate_pack.packages_dir(self.paths).exists())
        self.assertFalse(migrate_pack.ledger_path(self.paths).exists())
        self.assertFalse(migrate_pack.review_path(self.paths).exists())

    def test_export_creates_package_and_short_code(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        report = migrate_pack.run_export(self.paths, grant_ttl=72)
        self.assertTrue(Path(report["package"]).is_file())
        self.assertEqual(len(report["grant"].replace("-", "")), keys.CODE_LENGTH)
        self.assertEqual(report["items"], 1)
        self.assertEqual(len(report["root_fingerprint"]), 12)

    def test_header_and_body_contain_no_memory_text(self):
        token = "独特摘要词ZT9X"
        self.make(name="带标记的条目", abstract="%s 与索引重建" % token)
        report = migrate_pack.run_export(self.paths, grant_ttl=72)
        raw = Path(report["package"]).read_bytes()
        self.assertNotIn(token.encode(), raw)
        self.assertNotIn("索引重建".encode(), raw)

    def test_short_code_reaches_payload(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        report = migrate_pack.run_export(self.paths, grant_ttl=72)
        pkg = migrate_pack.read_package(report["package"])
        payload = migrate_pack.open_payload(pkg, grant_code=report["grant"])
        self.assertIn("store/", "\n".join(migrate_pack.read_payload(payload).keys()))

    def test_rotate_makes_old_code_useless(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        first = migrate_pack.run_export(self.paths, grant_ttl=72)
        second = migrate_pack.run_export(self.paths, grant_ttl=72,
                                         rotate_from=first["package_id"])
        pkg = migrate_pack.read_package(second["package"])
        with self.assertRaises(Exception):
            migrate_pack.open_payload(pkg, grant_code=first["grant"])
        self.assertTrue(migrate_pack.open_payload(pkg, grant_code=second["grant"]))

    def test_blocked_until_review_approved(self):
        docs = Path(self.tmp.name) / "docs"
        docs.mkdir()
        (docs / "高密度原文.md").write_text(KNOWLEDGE_DOC, encoding="utf-8")
        self.make(name="引用原文", abstract="检索架构说明", reason="见 高密度原文.md")
        rules = self._rules([docs])

        with self.assertRaises(BlockedError):
            migrate_pack.run_export(self.paths, rules_path=rules, grant_ttl=72)
        self.assertFalse(migrate_pack.packages_dir(self.paths).exists())

        # 人工批准后放行
        review = json.loads(migrate_pack.review_path(self.paths).read_text(encoding="utf-8"))
        for item in review["items"]:
            item["approved"] = True
        migrate_pack.review_path(self.paths).write_text(
            json.dumps(review, ensure_ascii=False), encoding="utf-8")
        report = migrate_pack.run_export(self.paths, rules_path=rules, grant_ttl=72)
        self.assertTrue(Path(report["package"]).is_file())

    def test_force_skips_review_block(self):
        docs = Path(self.tmp.name) / "docs"
        docs.mkdir()
        (docs / "高密度原文.md").write_text(KNOWLEDGE_DOC, encoding="utf-8")
        self.make(name="引用原文", abstract="检索架构说明", reason="见 高密度原文.md")
        report = migrate_pack.run_export(self.paths, rules_path=self._rules([docs]),
                                         grant_ttl=72, force=True)
        self.assertTrue(Path(report["package"]).is_file())

    def test_no_root_key_fails_instead_of_generating(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        self.key_file.unlink()
        with self.assertRaises(ValidationError) as ctx:
            migrate_pack.run_export(self.paths, grant_ttl=72)
        self.assertIn("无根密钥", str(ctx.exception))
        self.assertFalse(self.key_file.exists())

    def test_migration_dir_is_outside_git_tracked_data_dir(self):
        migration = migrate_pack.migration_dir(self.paths).resolve()
        root = Path(self.paths.root).resolve()
        self.assertFalse(str(migration).startswith(str(root) + os.sep),
                         "迁移产物目录必须在数据目录（git 仓库）之外")

    def test_artifacts_live_outside_data_dir(self):
        self.make(name="索引重建", abstract="索引重建的分层策略")
        report = migrate_pack.run_export(self.paths, grant_ttl=72)
        package = Path(report["package"]).resolve()
        data_dir = Path(self.paths.root).resolve()
        self.assertFalse(str(package).startswith(str(data_dir) + os.sep),
                         "包不得落在数据目录（git 仓库）内部")
        self.assertTrue(migrate_pack.ledger_path(self.paths).is_file())
