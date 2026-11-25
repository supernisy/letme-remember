"""新机演练：把「换一台电脑」压成一次可重复的测试。

旧机与新机各有一套独立家目录（`LMR_HOME`），密钥、配置、数据、迁移目录
互不接触。新机那侧全部用真实命令行跑：导入 → 检索 → 自检，任一步不通
就算这次迁移没交付。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

from lmr import config, crypto, migrate_pack, store
from tests.base import candidate

pytestmark = pytest.mark.e2e

REPO = Path(__file__).resolve().parents[2]
SHORT_CODE = re.compile(r"[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}")


def _cli(home: Path, *args, timeout=180):
    env = dict(os.environ)
    env["LMR_HOME"] = str(home)
    env["LMR_DISABLE_EMBEDDING"] = "1"
    env.pop("LMR_DATA_DIR", None)
    env.pop("LMR_MIGRATION_DIR", None)
    return subprocess.run(
        [sys.executable, str(REPO / "mem.py"), *args],
        cwd=str(REPO), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout)


class NewMachineDrillTest(unittest.TestCase):
    def setUp(self):
        if not crypto.available():
            raise unittest.SkipTest("未安装 cryptography，跳过加密用例")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.old_home = base / "old-machine"
        self.new_home = base / "new-machine"

        # 旧机：数据与用户级配置都落在临时家目录，不触碰真实 ~/.letme-remember
        with mock.patch.object(config, "USER_CONFIG_PATH", self.old_home / "config.json"), \
                mock.patch.object(config, "USER_CONFIG_DIR", self.old_home):
            self.old_paths = store.init_data_dir(self.old_home / "data", sample=False)
        self.settings = dict(config.DEFAULT_SETTINGS)

        # 旧机根密钥：导出与解密都用它
        self.root_key = crypto.ensure_key(self.old_home / "backup.key")
        self.assertIsNotNone(self.root_key)

        self.docs = base / "docs"
        self.docs.mkdir()
        (self.docs / "架构说明.md").write_text(
            "## 结论\n\n索引可离线重建，不依赖网络。\n\n## 取舍\n\n向量缓存换启动时间。\n",
            encoding="utf-8")

        store.record(self.old_paths, self.settings, candidate(
            name="索引重建策略", abstract="索引重建的分层与缓存策略",
            reason="细节见 架构说明.md，原文随包带走"))
        store.record(self.old_paths, self.settings, candidate(
            name="向量缓存取舍", abstract="向量缓存与暴力扫描的取舍",
            reason="旧文见 lost/已删除.md"))
        store.record(self.old_paths, self.settings, candidate(
            name="某公司终面复盘", abstract="终面流程、薪资区间与 offer 对比",
            reason="求职类记录，按筛选档位排除"))

        # 旧机数据目录里有非默认设置：新机应当继承（机器相关项除外）
        config_path = Path(self.old_paths.config)
        payload = json.loads(config_path.read_text(encoding="utf-8"))
        payload["max_results"] = 33
        payload["llm_api_key"] = "sk-should-not-travel"
        payload["llm_base_url"] = "https://internal.example/v1"
        config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        self.rules = base / "rules.json"
        self.rules.write_text(
            json.dumps({"search_roots": [str(self.docs)]}, ensure_ascii=False),
            encoding="utf-8")

    def _export(self):
        result = _cli(self.old_home, "export", "--rules", str(self.rules), "--grant-ttl", "72")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        package = re.search(r"包路径\s+(\S.+\.lmrpkg)", result.stdout)
        code = SHORT_CODE.search(result.stdout)
        self.assertIsNotNone(package, result.stdout)
        self.assertIsNotNone(code, result.stdout)
        return Path(package.group(1).strip()), code.group(0)

    def test_new_machine_can_run(self):
        package, code = self._export()

        # 包内自解释：新机手边没有旧机对话，靠这三份文件落地
        pkg = migrate_pack.read_package(package)
        files = migrate_pack.read_payload(
            migrate_pack.open_payload(pkg, root_key=self.root_key))
        self.assertIn(migrate_pack.SETUP_NAME, files)
        self.assertIn(migrate_pack.ENV_NAME, files)
        self.assertIn(migrate_pack.REQUIREMENTS_NAME, files)
        setup = files[migrate_pack.SETUP_NAME].decode("utf-8")
        self.assertIn("python mem.py doctor", setup)
        self.assertIn(str(pkg["header"]["items"]), setup)
        # 包内说明必须指向双击脚本：它是新机的默认路径，说明里漏了等于让人手动敲
        self.assertIn("switch-machine", setup)
        env_info = json.loads(files[migrate_pack.ENV_NAME].decode("utf-8"))
        self.assertEqual(env_info["format"], "lmr-env/1")
        self.assertTrue(env_info["python_min"])
        # 说明文件里不能出现旧机绝对路径：导入时会被改写，写进去就是误导
        self.assertNotIn(str(self.old_paths.root), setup)
        # 包内配置不带凭据、不带机器路径
        pkg_config = json.loads(files["config.json"].decode("utf-8"))
        self.assertNotIn("data_dir", pkg_config)
        self.assertNotIn("llm_api_key", pkg_config)
        self.assertNotIn("llm_base_url", pkg_config)   # 机器痕迹，不进包
        self.assertIn("max_results", pkg_config)       # 纯行为参数，随包走

        # 新机第一次落地：只有包和一把短码。先试运行，再正式导入——
        # 试运行不得消耗短码，否则用户照说明操作会把自己锁死。
        dry = _cli(self.new_home, "import", "--from", str(package),
                   "--grant", code, "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("试运行通过", dry.stdout)

        result = _cli(self.new_home, "import", "--from", str(package), "--grant", code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("导入完成", result.stdout)
        self.assertIn("python mem.py doctor", result.stdout)
        self.assertIn("补入", result.stdout)
        # 凭据与机器路径不得出现在报告里
        self.assertNotIn("data_dir", result.stdout)

        new_paths = config.Paths(self.new_home / "data")
        names = sorted(p.name for p in new_paths.store.glob("*.md"))
        self.assertEqual(len(names), 2)
        texts = "\n".join((new_paths.store / n).read_text(encoding="utf-8") for n in names)
        self.assertNotIn("终面复盘", texts)
        self.assertIn("索引重建", texts)
        self.assertTrue((new_paths.attachments / "架构说明.md").is_file())

        # 新机确实能查：真命令行、真索引
        result = _cli(self.new_home, "recall", "索引重建")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("索引重建", result.stdout)

        # 新机自检：不允许出现 FAIL
        result = _cli(self.new_home, "doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("[FAIL]", result.stdout)

        # 审计闭环：导入在私有 git 里留了一条提交
        log = subprocess.run(
            ["git", "log", "--oneline"], cwd=str(new_paths.root),
            capture_output=True, text=True, encoding="utf-8")
        self.assertIn("import:", log.stdout)

        # 可移植设置继承了，机器相关路径没跟着搬
        new_config = json.loads(Path(new_paths.config).read_text(encoding="utf-8"))
        self.assertEqual(new_config["max_results"], 33)
        self.assertNotIn("llm_api_key", new_config)
        self.assertNotEqual(new_config.get("data_dir"), str(self.old_paths.root))

        # MEMORY.md 按新库重建，不是旧机那份
        self.assertTrue(new_paths.memory_md.is_file())

    def test_wrong_grant_does_not_touch_new_machine(self):
        package, _ = self._export()
        result = _cli(self.new_home, "import", "--from", str(package),
                      "--grant", "AAAA-AAAA-AAAA")
        self.assertNotEqual(result.returncode, 0)
        store_dir = config.Paths(self.new_home / "data").store
        self.assertEqual(list(store_dir.glob("*.md")) if store_dir.is_dir() else [], [])
