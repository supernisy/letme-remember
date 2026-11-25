"""迁移包导入（lmr.migrate_pack 导入部分）单元测试。"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

from lmr import backup as backup_module
from lmr import config, crypto, keys, migrate, migrate_pack, store
from lmr.errors import CredentialError, IntegrityError, ValidationError
from tests.base import MemTestCase

pytestmark = pytest.mark.unit


class ImportTest(MemTestCase):
    def setUp(self):
        super().setUp()
        if not crypto.available():
            raise unittest.SkipTest("未安装 cryptography，跳过加密用例")
        self.key_file = Path(self.tmp.name) / "backup.key"
        self.patch = mock.patch.object(backup_module, "KEY_FILE", self.key_file)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.root_key = crypto.ensure_key(self.key_file)

        # 导出侧与导入侧各用一个迁移目录，模拟两台机器。
        self.src_migration = tempfile.TemporaryDirectory()
        self.addCleanup(self.src_migration.cleanup)
        self.dst_migration = tempfile.TemporaryDirectory()
        self.addCleanup(self.dst_migration.cleanup)

        self.source = self.paths
        self.target_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.target_dir.cleanup)
        self.target = store.init_data_dir(Path(self.target_dir.name), sample=False)

    def use_migration(self, which):
        os.environ[config.ENV_MIGRATION_DIR] = (
            self.src_migration.name if which == "src" else self.dst_migration.name)

    def _export(self, grant_ttl=72):
        self.use_migration("src")
        self.make(name="索引重建", abstract="索引重建的分层策略",
                  reason="原始文件在 %s/store 下" % self.source.root)
        return migrate_pack.run_export(self.source, grant_ttl=grant_ttl)

    def test_import_with_root_key(self):
        report = self._export()
        self.use_migration("dst")
        result = migrate_pack.run_import(
            self.target, report["package"], root_key=self.root_key, rebuild_index=False)
        self.assertEqual(result["entries"], 1)
        files = list(Path(self.target.store).glob("*.md"))
        self.assertEqual(len(files), 1)
        meta, body = __import__("lmr.frontmatter", fromlist=["parse"]).parse(
            files[0].read_text(encoding="utf-8"))
        self.assertEqual(meta["host"], migrate_pack.DEFAULT_NEW_HOST)
        self.assertIn("migrated-from:", "|".join(meta["provenance"]))
        # 旧机绝对路径被改写为新机路径
        self.assertIn(str(self.target.root), body)
        self.assertNotIn(str(self.source.root), body)

    def test_wrong_root_key_leaves_target_untouched(self):
        report = self._export()
        self.use_migration("dst")
        with self.assertRaises(IntegrityError):
            migrate_pack.run_import(
                self.target, report["package"],
                root_key=crypto.generate_key(), rebuild_index=False)
        self.assertEqual(list(Path(self.target.store).glob("*.md")), [])

    def test_import_with_grant_then_consumed(self):
        report = self._export()
        self.use_migration("dst")
        result = migrate_pack.run_import(
            self.target, report["package"], grant=report["grant"], rebuild_index=False)
        self.assertEqual(result["entries"], 1)
        with self.assertRaises(CredentialError) as ctx:
            migrate_pack.run_import(
                self.target, report["package"], grant=report["grant"], rebuild_index=False)
        self.assertIn("使用过", str(ctx.exception))

    def test_expired_grant_rejected(self):
        self.use_migration("src")
        self.make(name="索引重建", abstract="索引重建的分层策略")
        report = migrate_pack.run_export(self.source, grant_ttl=1)
        grant = json.loads(
            Path(report["package"]).read_bytes().split(b"\n")[2].decode("utf-8"))["grants"][0]
        grant["expiry"] = "2020-01-01T00:00:00+08:00"
        # 直接构造一个过期包
        pkg_key = crypto.unwrap_key(
            json.loads(Path(report["package"]).read_bytes().split(b"\n")[2].decode())["keyring"],
            self.root_key)
        payload = migrate_pack.open_payload(
            migrate_pack.read_package(report["package"]), root_key=self.root_key)
        raw = migrate_pack.build_package(
            payload, pkg_key, {"package_id": "expired", "created": "2026-01-01", "items": 1}, grant)
        expired_path = Path(self.src_migration.name) / "expired.lmrpkg"
        expired_path.write_bytes(raw)

        self.use_migration("dst")
        with self.assertRaises(CredentialError) as ctx:
            migrate_pack.run_import(self.target, expired_path, grant=report["grant"],
                                    rebuild_index=False)
        self.assertIn("过期", str(ctx.exception))

    def test_missing_credential_raises(self):
        report = self._export()
        self.use_migration("dst")
        with self.assertRaises(ValidationError) as ctx:
            migrate_pack.run_import(self.target, report["package"], rebuild_index=False)
        self.assertIn("一次性钥匙或根密钥", str(ctx.exception))

    def test_dry_run_writes_nothing(self):
        report = self._export()
        self.use_migration("dst")
        result = migrate_pack.run_import(
            self.target, report["package"], root_key=self.root_key,
            rebuild_index=False, dry_run=True)
        self.assertEqual(result["entries"], 1)
        self.assertEqual(list(Path(self.target.store).glob("*.md")), [])

    def test_existing_file_not_overwritten_without_force(self):
        report = self._export()
        self.use_migration("dst")
        migrate_pack.run_import(self.target, report["package"], root_key=self.root_key,
                                rebuild_index=False)
        existing = list(Path(self.target.store).glob("*.md"))[0]
        before = hashlib.sha256(existing.read_bytes()).hexdigest()
        result = migrate_pack.run_import(self.target, report["package"], root_key=self.root_key,
                                         rebuild_index=False)
        self.assertEqual(result["imported"], 0)
        self.assertTrue(result["skipped"])
        self.assertEqual(hashlib.sha256(existing.read_bytes()).hexdigest(), before)

    def test_entry_count_mismatch_rejected(self):
        self.use_migration("src")
        self.make(name="索引重建", abstract="索引重建的分层策略")
        report = migrate_pack.run_export(self.source)
        pkg = migrate_pack.read_package(report["package"])
        payload = migrate_pack.open_payload(pkg, root_key=self.root_key)
        pkg_key = crypto.generate_key()
        bad = migrate_pack.build_package(
            payload, pkg_key,
            {"package_id": "bad", "created": "2026-11-25", "items": 99}, None)
        bad_path = Path(self.src_migration.name) / "bad.lmrpkg"
        bad_path.write_bytes(bad)
        self.use_migration("dst")
        with self.assertRaises(IntegrityError) as ctx:
            migrate_pack.run_import(self.target, bad_path, root_key=self.root_key,
                                    rebuild_index=False)
        self.assertIn("条目数不一致", str(ctx.exception))

    def test_inspect_needs_no_credential(self):
        report = self._export()
        info = migrate_pack.inspect(report["package"])
        self.assertEqual(info["items"], 1)
        self.assertTrue(info["has_grant"])
        self.assertEqual(len(info["payload_sha256"]), 64)

    def test_broken_refs_listed(self):
        self.use_migration("src")
        self.make(name="引用丢失文档", abstract="检索架构",
                  reason="见 lost/不存在.md")
        report = migrate_pack.run_export(self.source)
        self.use_migration("src")
        broken = migrate_pack.broken_refs(self.source, report["package_id"])
        self.assertEqual(len(broken), 1)
        self.assertEqual(broken[0]["ref"], "lost/不存在.md")
