"""迁移端到端：源库导出 → 新目录导入。

隔离铁律：两个数据目录都在临时目录里，密钥指向临时文件，不触碰真实记忆。
验证的是「跨机之后用户看到的结果」，不是某个函数的返回值。
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

from lmr import backup as backup_module
from lmr import config, crypto, migrate_pack, store
from tests.base import MemTestCase

pytestmark = pytest.mark.e2e


class MigrationEndToEndTest(MemTestCase):
    """源库含求职类、干净原文引用与断链引用，导入后逐项核对。"""

    def setUp(self):
        super().setUp()
        if not crypto.available():
            raise unittest.SkipTest("未安装 cryptography，跳过加密用例")

        self.key_file = Path(self.tmp.name) / "backup.key"
        self.patch = mock.patch.object(backup_module, "KEY_FILE", self.key_file)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.root_key = crypto.ensure_key(self.key_file)

        self.src_migration = tempfile.TemporaryDirectory()
        self.addCleanup(self.src_migration.cleanup)
        self.dst_migration = tempfile.TemporaryDirectory()
        self.addCleanup(self.dst_migration.cleanup)

        self.docs = Path(self.tmp.name) / "docs"
        self.docs.mkdir()
        (self.docs / "架构说明.md").write_text(
            "## 结论\n\n索引重建可离线完成，不依赖网络。\n", encoding="utf-8")

        self.source = self.paths
        self.target_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.target_tmp.cleanup)
        self.target = store.init_data_dir(Path(self.target_tmp.name), sample=False)

        # 一条求职类（必须被排除）
        self.make(name="某公司终面复盘", abstract="某公司终面流程与问题记录")
        # 两条工作类：一条引用可定位原文，一条引用已丢失原文
        self.make(name="索引重建策略", abstract="索引重建的分层与缓存策略",
                  reason="细节见 架构说明.md")
        self.make(name="向量缓存取舍", abstract="向量缓存与暴力扫描的取舍",
                  reason="旧文见 lost/已删除.md")

    def _rules(self):
        path = Path(self.tmp.name) / "rules.json"
        path.write_text(json.dumps({"search_roots": [str(self.docs)]}), encoding="utf-8")
        return path

    def test_full_migration(self):
        os.environ[config.ENV_MIGRATION_DIR] = self.src_migration.name
        self.addCleanup(os.environ.pop, config.ENV_MIGRATION_DIR, None)

        report = migrate_pack.run_export(self.source, rules_path=self._rules(), grant_ttl=72)
        self.assertEqual(report["items"], 2)
        self.assertEqual(report["plan"]["counts"]["excluded_job"], 1)

        # 明文头不可见任何记忆文本
        raw = Path(report["package"]).read_bytes()
        head = b"\n".join(raw.split(b"\n")[:3])
        for token in ("索引重建", "向量缓存", "终面复盘"):
            self.assertNotIn(token.encode(), head)

        # 换到"新机"：迁移目录与数据目录都不同
        os.environ[config.ENV_MIGRATION_DIR] = self.dst_migration.name
        result = migrate_pack.run_import(
            self.target, report["package"], grant=report["grant"],
            rebuild_index=False)

        self.assertEqual(result["entries"], 2)
        self.assertEqual(result["imported"], 2)
        imported = sorted(p.name for p in Path(self.target.store).glob("*.md"))
        self.assertEqual(len(imported), 2)

        texts = "\n".join(
            (Path(self.target.store) / name).read_text(encoding="utf-8") for name in imported)
        self.assertNotIn("终面复盘", texts)          # 求职类没有过去
        self.assertIn("索引重建", texts)
        self.assertEqual(result["new_host"], migrate_pack.DEFAULT_NEW_HOST)

        # 附件随行
        attachments = sorted(p.name for p in Path(self.target.attachments).glob("*"))
        self.assertIn("架构说明.md", attachments)

        # 断链清单可查
        broken = migrate_pack.broken_refs(self.target, report["package_id"])
        self.assertEqual([b["ref"] for b in broken], ["lost/已删除.md"])

        # 短码只能用一次
        from lmr.errors import CredentialError
        with self.assertRaises(CredentialError):
            migrate_pack.run_import(self.target, report["package"],
                                    grant=report["grant"], rebuild_index=False)
