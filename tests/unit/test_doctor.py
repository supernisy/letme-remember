"""自检命令：判据必须准——把「能用」误判成「不能用」比不检查更糟。"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

from lmr import backup as backup_module
from lmr import config, doctor, store
from tests.base import MemTestCase

pytestmark = pytest.mark.unit


def _by_id(report, cid):
    for check in report["checks"]:
        if check["id"] == cid:
            return check
    return None


class DoctorCleanTest(MemTestCase):
    def test_clean_library_is_ok(self):
        self.make()
        report = doctor.run(self.paths, self.settings)
        self.assertTrue(report["ok"])
        self.assertEqual(report["counts"][doctor.FAIL], 0)
        for cid in ("data-dir", "entries", "index", "search", "config"):
            self.assertIsNotNone(_by_id(report, cid), cid)
        self.assertEqual(doctor.exit_code(report), 0)

    def test_search_check_actually_hits(self):
        self.make(name="索引重建策略", abstract="索引重建的分层与缓存策略")
        check = _by_id(doctor.run(self.paths, self.settings), "search")
        self.assertEqual(check["level"], doctor.OK)
        self.assertIn("命中", check["detail"])

    def test_soft_deleted_entry_not_counted_active(self):
        self.make(name="保留条目", abstract="保留条目：活跃计数的对照组")
        gone = self.make(name="软删条目", abstract="软删条目：不应计入活跃")
        store.soft_delete(self.paths, self.settings, gone["id"], reason="测试软删除")
        report = doctor.run(self.paths, self.settings)
        entries = _by_id(report, "entries")
        self.assertEqual(entries["level"], doctor.OK)
        self.assertIn("活跃 1 条", entries["detail"])
        index = _by_id(report, "index")
        self.assertEqual(index["level"], doctor.OK, index["detail"])
        self.assertNotIn("不一致", index["detail"])

    def test_unparsable_store_file_still_counts_active(self):
        self.make(name="正常条目", abstract="正常条目：活跃计数的对照组")
        (self.paths.store / "decision--坏文件.md").write_text("不是文件头\n", encoding="utf-8")
        report = doctor.run(self.paths, self.settings)
        entries = _by_id(report, "entries")
        self.assertIn("活跃 2 条", entries["detail"])


class DoctorUninitializedTest(unittest.TestCase):
    def test_missing_data_dir_is_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "不存在"
            paths = config.Paths(target)
            report = doctor.run(paths, dict(config.DEFAULT_SETTINGS))
            self.assertFalse(report["ok"])
            self.assertEqual(_by_id(report, "data-dir")["level"], doctor.FAIL)
            self.assertEqual(doctor.exit_code(report), 8)
            self.assertFalse(target.exists())  # 自检不许顺手建目录


class DoctorDegradationTest(MemTestCase):
    def test_missing_index_is_fail_and_skips_search(self):
        self.make()
        shutil.rmtree(self.paths.index)
        report = doctor.run(self.paths, self.settings)
        self.assertFalse(report["ok"])
        self.assertEqual(_by_id(report, "index")["level"], doctor.FAIL)
        self.assertEqual(_by_id(report, "search")["level"], doctor.WARN)
        self.assertIn("rebuild", _by_id(report, "index")["hint"])

    def test_missing_root_key_warns_but_still_usable(self):
        self.make()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(backup_module, "KEY_FILE", Path(tmp) / "无.key"):
                report = doctor.run(self.paths, self.settings)
        self.assertTrue(report["ok"])
        self.assertEqual(_by_id(report, "root-key")["level"], doctor.WARN)
        self.assertIn("读记忆不受影响", _by_id(report, "root-key")["hint"])

    def test_config_drift_warns(self):
        self.make()
        config_path = Path(self.paths.config)
        config_path.write_text(
            json.dumps({"data_dir": "D:/别的机器/data"}, ensure_ascii=False), encoding="utf-8")
        check = _by_id(doctor.run(self.paths, self.settings), "config")
        self.assertEqual(check["level"], doctor.WARN)
        self.assertIn("D:/别的机器/data", check["detail"])

    def test_missing_git_warns(self):
        self.make()
        with mock.patch.object(doctor, "_has_git", return_value=False):
            check = _by_id(doctor.run(self.paths, self.settings), "git")
        self.assertEqual(check["level"], doctor.WARN)

    def test_report_is_json_serializable(self):
        self.make()
        text = json.dumps(doctor.run(self.paths, self.settings), ensure_ascii=False)
        self.assertIn("checks", text)
