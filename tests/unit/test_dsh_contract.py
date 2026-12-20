"""DSH 接入回写后的引擎契约：只读召回、host/path 贯通、注入行格式、防稀释预检。"""

import contextlib
import io
import json
import os
import sqlite3
from unittest import mock

from lmr import cli, config, dedupe, index, serve
from lmr.errors import InternalError
from tests.base import MemTestCase


class DshContractBase(MemTestCase):
    def setUp(self):
        super().setUp()
        self.settings["embedding_enabled"] = False

    def idx(self):
        return index.Index(self.paths, self.settings)

    def access_count(self, entry_id):
        if not self.paths.db.is_file():
            return 0
        conn = sqlite3.connect(str(self.paths.db))
        try:
            row = conn.execute("SELECT count FROM access WHERE id=?", (entry_id,)).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(list(argv))
            except SystemExit as exc:  # --help 由 argparse 直接退出
                code = exc.code if isinstance(exc.code, int) else 1
        return code, out.getvalue(), err.getvalue()


class TestReadonlyRecall(DshContractBase):
    def test_recall_includes_host_and_path(self):
        written = self.make(name="DSH来源条目", abstract="DSH 来源测试摘要", host="dsh", author="dsh")
        hits = self.idx().recall("DSH 来源测试", limit=5)
        hit = next(h for h in hits if h["id"] == written["id"])
        self.assertEqual(hit["host"], "dsh")
        self.assertTrue(hit["path"].startswith(str(self.paths.store) + os.sep))

    def test_readonly_does_not_record_access_or_sync(self):
        written = self.make(name="只读计数条目", abstract="只读测试摘要")
        self.idx().recall("只读测试")
        self.assertEqual(self.access_count(written["id"]), 1)
        with mock.patch.object(index.Index, "sync", side_effect=AssertionError("readonly 不得 sync")):
            hits = self.idx().recall("只读测试", readonly=True)
        self.assertTrue(hits)
        self.assertEqual(self.access_count(written["id"]), 1)

    def test_env_readonly_forces_pure_read(self):
        written = self.make(name="环境只读条目", abstract="环境只读摘要")
        with mock.patch.dict(os.environ, {config.ENV_READONLY: "1"}, clear=False):
            hits = self.idx().recall("环境只读")
        self.assertTrue(hits)
        self.assertEqual(self.access_count(written["id"]), 0)

    def test_env_skip_access_log_keeps_sync(self):
        written = self.make(name="跳过计数条目", abstract="跳过计数摘要")
        with mock.patch.dict(os.environ, {config.ENV_SKIP_ACCESS_LOG: "1"}, clear=False):
            hits = self.idx().recall("跳过计数")
        self.assertTrue(hits)
        self.assertEqual(self.access_count(written["id"]), 0)

    def test_readonly_missing_index_raises_without_writing(self):
        if self.paths.db.exists():
            self.paths.db.unlink()
        with self.assertRaises(InternalError):
            self.idx().recall("任意", readonly=True)
        self.assertFalse(self.paths.db.exists())


class TestServeAndInjection(DshContractBase):
    def test_serve_recall_json_has_host_path_and_is_readonly(self):
        written = self.make(name="服务契约条目", abstract="服务契约摘要", host="dsh")
        rows = serve._recall_json(self.idx(), self.paths, self.settings, "服务契约", 5, readonly=True)
        self.assertTrue(rows)
        row = next(r for r in rows if r["id"] == written["id"])
        for key in ("id", "abstract", "type", "score", "semantic", "host", "path"):
            self.assertIn(key, row)
        self.assertEqual(row["host"], "dsh")
        self.assertEqual(self.access_count(written["id"]), 0)

    def test_client_recall_sends_readonly_flag(self):
        sent = []

        class FakeSocket:
            def settimeout(self, _timeout):
                pass

            def connect(self, _addr):
                pass

            def sendall(self, data):
                sent.append(data)

            def recv(self, _size):
                return b'{"ok":true,"results":[]}\n'

            def close(self):
                pass

        with mock.patch.object(serve.socket, "socket", return_value=FakeSocket()):
            result = serve.client_recall("查询", limit=3, readonly=True)
        self.assertEqual(result, {"ok": True, "results": []})
        payload = json.loads(sent[0].decode("utf-8"))
        self.assertEqual(payload["op"], "recall")
        self.assertIs(payload["readonly"], True)

    def test_inject_line_carries_host(self):
        written = self.make(name="注入标签条目", abstract="注入标签摘要", host="dsh")
        self.idx().build_memory_md(query="注入标签", limit=3)
        text = self.paths.memory_md.read_text(encoding="utf-8")
        self.assertIn("[%s|dsh]" % written["id"], text)

    def test_cli_recall_readonly_flag(self):
        written = self.make(name="命令行只读条目", abstract="命令行只读摘要")
        code, out, err = self.run_cli("recall", "命令行只读", "--readonly")
        self.assertEqual(code, 0, err)
        rows = json.loads(out)
        self.assertTrue(any(r["id"] == written["id"] for r in rows))
        self.assertTrue(all("host" in r and "path" in r for r in rows))
        self.assertEqual(self.access_count(written["id"]), 0)


class TestRecordHostAndHelp(DshContractBase):
    def test_record_host_lands_in_frontmatter(self):
        code, out, err = self.run_cli(
            "record", "--name", "显式宿主条目", "--abstract", "显式宿主摘要",
            "--type", "semantic", "--conclusion", "结论正文", "--reason", "理由正文",
            "--author", "dsh", "--host", "dsh",
        )
        self.assertEqual(code, 0, err)
        written = json.loads(out)
        path = self.paths.store / (written["id"] + ".md")
        text = path.read_text(encoding="utf-8")
        self.assertIn("host: dsh", text)

    def test_record_help_uses_coala_types(self):
        _code, out, _err = self.run_cli("record", "--help")
        self.assertIn("semantic", out)
        self.assertIn("episodic", out)
        self.assertIn("procedural", out)
        self.assertNotIn("9 类", out)
        self.assertIn("--host", out)


class TestDedupe(DshContractBase):
    def test_similarity_levels(self):
        base = "虚构测试条目：长期记忆采用纯文本文件"
        self.assertEqual(dedupe.similarity(base, base), 1.0)
        self.assertGreaterEqual(dedupe.similarity(base, "长期记忆采用纯文本文件作为唯一真相源"), dedupe.NEAR_AT)
        self.assertLess(dedupe.similarity(base, "完全无关的另一句话内容"), dedupe.NEAR_AT)

    def test_noise_shapes(self):
        self.assertIsNotNone(dedupe.noise_hit("DSH 文件策略为 danger-full-access"))
        self.assertIsNotNone(dedupe.noise_hit("服务监听 127.0.0.1 端口 7867"))
        self.assertIsNotNone(dedupe.noise_hit("TOKENPLAN api_key 配置"))
        self.assertIsNone(dedupe.noise_hit("长期记忆以纯文本文件为唯一真相源"))

    def test_check_reports_same_and_near(self):
        existing = [
            {"id": "a", "host": "dsh", "abstract": "长期记忆采用纯文本文件作为唯一真相源"},
            {"id": "b", "host": "workbuddy", "abstract": "完全无关的条目"},
        ]
        result = dedupe.check("长期记忆采用纯文本文件作为唯一真相源", "", existing)
        self.assertTrue(result["blocked"])
        self.assertIsNone(result["noise"])
        top = result["collisions"][0]
        self.assertEqual(top["id"], "a")
        self.assertEqual(top["host"], "dsh")
        self.assertEqual(top["level"], "same")
        self.assertTrue(all(c["id"] != "b" for c in result["collisions"]))

    def test_cli_check_duplicate_is_readonly(self):
        self.make(name="既有条目", abstract="长期记忆采用纯文本文件作为唯一真相源")
        before = len(self.files())
        code, out, err = self.run_cli(
            "check-duplicate", "--abstract", "长期记忆采用纯文本文件作为唯一真相源")
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertTrue(payload["blocked"])
        self.assertEqual(payload["collisions"][0]["level"], "same")
        self.assertEqual(len(self.files()), before)
        for path in self.paths.store.glob("*.md"):
            entry_id = path.stem
            self.assertEqual(self.access_count(entry_id), 0)

    def test_cli_check_duplicate_noise_blocks_early(self):
        code, out, err = self.run_cli(
            "check-duplicate", "--abstract", "DSH 文件策略为 danger-full-access")
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertTrue(payload["blocked"])
        self.assertIsNotNone(payload["noise"])
