"""命令行接口与端到端验收：六个命令、退出码、按标识读正文、依赖降级、README 闭环。"""

import contextlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lmr import cli

import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
SENSITIVE = re.compile(r"薪资|职业定位|月薪|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}")

# @req 1.4 @req 5.1 @req 5.2 @req 5.3 @req 6.1 @req 6.2 @req 6.3


class TestCliE2E(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = os.environ.copy()
        self.env["LMR_DATA_DIR"] = self.tmp.name
        # 隔离铁律：禁用 embedding，避免 setUp 的 init 每次冷加载模型（13-15s）拖慢测试。
        self.env["LMR_DISABLE_EMBEDDING"] = "1"
        init = self.run_mem("init")
        self.assertEqual(init.returncode, 0, init.stderr)

    def run_mem(self, *args, extra_env=None):
        env = dict(self.env)
        env.update(extra_env or {})
        return subprocess.run(
            [sys.executable, str(ROOT / "mem.py"), *args],
            cwd=str(ROOT), env=env, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )

    def test_dependency_declaration_and_degradation(self):
        # @req 1.4
        requirement = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("==", requirement, "依赖必须固定版本，避免写入端与查询端分词漂移")
        self.assertEqual(self.run_mem("record", "--name", "降级测试", "--abstract",
                                      "虚构：长期记忆采用纯文本", "--type", "fact",
                                      "--conclusion", "记忆以文件保存", "--reason",
                                      "便于本地检索").returncode, 0)
        degraded = self.run_mem("recall", "记忆", extra_env={"LMR_DISABLE_TOKENIZER": "1"})
        self.assertEqual(degraded.returncode, 0, degraded.stderr)
        self.assertTrue(json.loads(degraded.stdout))

    def test_six_commands(self):
        # @req 5.1
        for command in ("record", "recall", "show", "invalidate", "rebuild", "list"):
            result = self.run_mem(command, "--help")
            self.assertEqual(result.returncode, 0, "%s --help 失败" % command)
            self.assertIn("usage", result.stdout.lower())
        written = json.loads(self.run_mem(
            "record", "--name", "端到端条目", "--abstract", "虚构：记忆写入与检索",
            "--type", "decision", "--conclusion", "记忆以纯文本文件保存",
            "--reason", "便于版本管理与本地检索",
        ).stdout)
        self.assertEqual(self.run_mem("recall", "记忆").returncode, 0)
        self.assertEqual(self.run_mem("show", written["id"]).returncode, 0)
        self.assertEqual(self.run_mem("invalidate", written["id"], "--by", "新条目").returncode, 0)
        self.assertEqual(self.run_mem("rebuild").returncode, 0)
        self.assertEqual(self.run_mem("list").returncode, 0)

    def test_host_and_readonly_recall(self):
        record = self.run_mem(
            "record", "--name", "宿主标签条目", "--abstract", "宿主标签摘要",
            "--type", "semantic", "--conclusion", "结论正文", "--reason", "理由正文",
            "--author", "dsh", "--host", "dsh",
        )
        self.assertEqual(record.returncode, 0, record.stderr)
        written = json.loads(record.stdout)
        shown = self.run_mem("show", written["id"])
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("host: dsh", shown.stdout)

        recalled = self.run_mem("recall", "宿主标签", "--readonly")
        self.assertEqual(recalled.returncode, 0, recalled.stderr)
        rows = json.loads(recalled.stdout)
        hit = next(row for row in rows if row["id"] == written["id"])
        self.assertEqual(hit["host"], "dsh")
        self.assertTrue(hit["path"].startswith(os.path.join(self.tmp.name, "store")))
        conn = sqlite3.connect(os.path.join(self.tmp.name, ".index", "index.db"))
        try:
            count = conn.execute(
                "SELECT count FROM access WHERE id=?", (written["id"],)).fetchone()
        finally:
            conn.close()
        self.assertIsNone(count, "只读召回不得写访问计数")

        help_text = self.run_mem("record", "--help").stdout
        self.assertIn("semantic", help_text)
        self.assertNotIn("9 类", help_text)

    def test_exit_codes(self):
        # @req 5.2
        self.assertEqual(self.run_mem("list").returncode, 0)
        invalid = self.run_mem("record", "--name", "缺少理由", "--abstract", "摘要",
                               "--type", "fact", "--conclusion", "只有结论")
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("理由", invalid.stderr)
        not_found = self.run_mem("show", "不存在的标识")
        self.assertEqual(not_found.returncode, 3)
        def boom(args):
            raise RuntimeError("boom")

        err = io.StringIO()
        with patch.dict(cli.HANDLERS, {"list": boom}):
            with contextlib.redirect_stderr(err):
                code = cli.main(["list"])
        self.assertEqual(code, 4)
        self.assertIn("内部错误", err.getvalue())
        self.assertNotIn("AKIA", err.getvalue())

    def test_show_by_locator(self):
        # @req 5.3
        written = json.loads(self.run_mem(
            "record", "--name", "按标识读取", "--abstract", "虚构：定位标识读取正文",
            "--type", "fact", "--conclusion", "结论内容",
            "--reason", "理由内容",
        ).stdout)
        shown = self.run_mem("show", written["id"])
        self.assertEqual(shown.returncode, 0)
        self.assertIn("结论内容", shown.stdout)
        self.assertIn("理由内容", shown.stdout)

    def test_import_preprocess_cli(self):
        # 只读预处理：help 退出码 0，空源返回空，产卡只进 staging
        help_result = self.run_mem("import-preprocess", "--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("usage", help_result.stdout.lower())

        # 空源：空目录返回空结果，退出码 0
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir(parents=True, exist_ok=True)
        empty_result = self.run_mem("import-preprocess", "--source", str(empty))
        self.assertEqual(empty_result.returncode, 0, empty_result.stderr)
        payload = json.loads(empty_result.stdout)
        self.assertEqual(payload["total_entries"], 0)
        self.assertEqual(payload["cards_written"], 0)

        # 合法源：产卡写 staging，报告不含正文
        src = Path(self.tmp.name) / "src.md"
        src.write_text(
            "---\nname: preference-笔记\nabstract: 偏好纯文本\ntype: preference\n"
            "created: 2026-01-01T00:00:00+00:00\nupdated: 2026-01-01T00:00:00+00:00\n"
            "valid_from: 2026-01-01\ninvalid_at:\nsuperseded_by:\nboost: 1.0\n"
            "author: human\nlinks:\nprovenance:\n---\n\n## 结论\n\n偏好用纯文本。\n\n"
            "## 理由\n\n便于检索。\n",
            encoding="utf-8",
        )
        result = self.run_mem("import-preprocess", "--source", str(src),
                              "--source-category", "preference", "--batch", "b1")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["cards_written"], 1)
        self.assertEqual(payload["verdict_counts"]["ok"], 1)
        # 报告不含正文
        self.assertNotIn("偏好用纯文本", result.stdout)

    def test_acceptance_record_exists(self):
        # @req 6.1
        record = ROOT / "docs" / "v1-acceptance.md"
        self.assertTrue(record.is_file())
        text = record.read_text(encoding="utf-8")
        self.assertIn("§7", text)
        self.assertIn("后续提案", text)

    def test_public_text_has_no_private_instances(self):
        # @req 6.2
        targets = [ROOT / "README.md", ROOT / "需求定稿.md", ROOT / "examples" / "sample_memory.md"]
        targets += sorted((ROOT / "docs").rglob("*.md"))
        targets += sorted((ROOT / "openspec" / "specs").rglob("*.md"))
        for path in targets:
            if not path.is_file():
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(
                    SENSITIVE.search(line),
                    "%s:%d 出现高敏感示例词或疑似真实凭据" % (path.name, number),
                )

    def test_readme_walkthrough(self):
        # @req 6.3
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for command in ("mem init", "mem record", "mem recall", "隐私", "降级"):
            self.assertIn(command, readme)
        # 按 README 的顺序从零跑通一次写入与一次检索
        with tempfile.TemporaryDirectory() as folder:
            env = {"LMR_DATA_DIR": folder}
            self.assertEqual(self.run_mem("init", extra_env=env).returncode, 0)
            written = self.run_mem(
                "record", "--name", "文档示例", "--abstract", "虚构：文档示例条目",
                "--type", "fact", "--conclusion", "示例结论", "--reason", "示例理由",
                extra_env=env,
            )
            self.assertEqual(written.returncode, 0, written.stderr)
            found = self.run_mem("recall", "示例", extra_env=env)
            self.assertEqual(found.returncode, 0)
            self.assertTrue(json.loads(found.stdout))

    def test_cli_output_is_utf8_regardless_of_locale(self):
        # @req 输出编码
        """Windows 中文环境下管道调用曾按 GBK 吐 JSON，调用方按 UTF-8 解码即静默乱码。

        这里刻意造最坏环境：移除 PYTHONUTF8、把子进程 PYTHONIOENCODING 钉成 gbk，
        再走 record → recall → show <中文 id> 全链路，要求 UTF-8 无损可解。
        """
        env = {k: v for k, v in self.env.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        env["PYTHONIOENCODING"] = "gbk"

        def run(*args):
            return subprocess.run(
                [sys.executable, str(ROOT / "mem.py"), *args],
                cwd=str(ROOT), env=env, capture_output=True,
            )

        self.assertEqual(run("init").returncode, 0)
        written = run("record", "--name", "编码探针", "--abstract", "探针：中文摘要不得变形",
                      "--type", "semantic", "--conclusion", "探针结论正文", "--reason", "验证输出编码")
        self.assertEqual(written.returncode, 0, written.stderr.decode("gbk", "replace"))
        try:
            payload = json.loads(written.stdout.decode("utf-8"))
        except UnicodeDecodeError as exc:
            self.fail("stdout 不是合法 UTF-8（引擎按 ANSI 代码页输出了）：%s / 前 48 字节 %r" % (exc, written.stdout[:48]))
        self.assertEqual(payload["id"], "semantic--编码探针")

        found = run("recall", "探针", "--readonly")
        self.assertEqual(found.returncode, 0, found.stderr.decode("gbk", "replace"))
        hits = json.loads(found.stdout.decode("utf-8"))
        self.assertTrue(hits, "只读召回应命中探针条目")
        self.assertNotIn("\ufffd", hits[0]["abstract"], "摘要出现替换字符说明解码错位")

        shown = run("show", payload["id"])
        self.assertEqual(shown.returncode, 0, shown.stderr.decode("gbk", "replace"))
        self.assertIn("探针结论正文", shown.stdout.decode("utf-8"))

    def test_store_writes_are_utf8_regardless_of_locale(self):
        # @req 落盘编码
        """落盘比 stdout 更要命：GBK 控制台下写回路径曾按 ANSI 代码页落盘，中文正文变成
        GBK 字节存进库里，而 `index.sync()` 与所有 `read_text` 一律按 UTF-8 读 ——
        条目当场读不回来（UnicodeDecodeError），这是数据损坏而不是显示问题。

        这里在最坏子进程环境（无 PYTHONUTF8 + PYTHONIOENCODING=gbk）下走
        record → archive → unarchive → soft-delete 四条写回，断言磁盘字节恒为合法 UTF-8。
        """
        env = {k: v for k, v in self.env.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        env["PYTHONIOENCODING"] = "gbk"
        data = Path(self.env["LMR_DATA_DIR"])
        body = "落盘编码必须与调用方代码页无关"

        def run(*args):
            return subprocess.run(
                [sys.executable, str(ROOT / "mem.py"), *args],
                cwd=str(ROOT), env=env, capture_output=True,
            )

        def assert_disk_is_utf8(label):
            offenders, found = [], False
            for f in sorted(data.rglob("*")):
                if not f.is_file() or f.suffix.lower() not in (".md", ".json", ".jsonl"):
                    continue
                raw = f.read_bytes()
                if not raw.strip():
                    continue
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError as exc:
                    offenders.append("%s（%s）" % (f.relative_to(data), exc))
                    continue
                if body in text:
                    found = True
            self.assertFalse(offenders, "%s 之后存在非 UTF-8 落盘文件：%s" % (label, "; ".join(offenders)))
            self.assertTrue(found, "%s 之后磁盘上找不到 UTF-8 原样的中文正文" % label)

        self.assertEqual(run("init").returncode, 0)
        written = run("record", "--name", "落盘编码探针", "--abstract", "探针：中文正文不得被代码页改写",
                      "--type", "semantic", "--conclusion", body, "--reason", "验证落盘编码")
        self.assertEqual(written.returncode, 0, written.stdout[:200])
        entry_id = json.loads(written.stdout.decode("utf-8"))["id"]
        assert_disk_is_utf8("record")

        for cmd in ("archive", "unarchive"):
            self.assertEqual(run(cmd, entry_id).returncode, 0, "%s 应成功" % cmd)
            assert_disk_is_utf8(cmd)
        self.assertEqual(run("soft-delete", entry_id, "--reason", "编码验证").returncode, 0)
        assert_disk_is_utf8("soft-delete")

    def test_importing_cli_does_not_reconfigure_streams(self):
        # @req 输出编码
        """以库形式 import 不应顺手改掉宿主进程的标准流：只比导入前后是否一致，与本机代码页无关。"""
        probe = subprocess.run(
            [sys.executable, "-c",
             "import sys;"
             "before = (sys.stdout.encoding, sys.stderr.encoding);"
             "import lmr.cli;"
             "after = (sys.stdout.encoding, sys.stderr.encoding);"
             "print('SAME' if before == after else 'CHANGED %s -> %s' % (before, after))"],
            cwd=str(ROOT), env=self.env, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertEqual(probe.stdout.strip(), "SAME",
                         "仅 import 就改掉流编码，说明重配置被放到了导入期而不是 main()")

