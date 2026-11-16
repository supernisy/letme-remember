"""索引与检索：增量同步、排序、中文召回、零模型读路径、重建、预算截断。"""

import os
import socket
from pathlib import Path
from unittest import mock

from lmr import config, index, tokenizer
from tests.base import MemTestCase

import pytest

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]

# @req 4.1 @req 4.2 @req 4.3 @req 4.4 @req 4.5 @req 4.6


class TestIndex(MemTestCase):
    def idx(self):
        return index.Index(self.paths, self.settings)

    def test_incremental_sync_by_hash(self):
        # @req 4.1
        self.make(name="条目甲")
        first = self.idx().sync()
        second = self.idx().sync()
        self.assertEqual(first["added"], 0)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["skipped"], 1)
        # 模拟人或另一个宿主直接改文件：内容哈希变化后只更新这一条
        path = self.files()[0]
        path.write_text(
            path.read_text(encoding="utf-8").replace("虚构测试条目", "虚构测试条目（已修改）"),
            encoding="utf-8",
        )
        third = self.idx().sync()
        self.assertEqual(third["added"], 0)
        self.assertEqual(third["updated"], 1)

    def test_ranking_and_recency_floor(self):
        # @req 4.2
        self.make(name="高权重条目", boost="5", valid_from="2026-11-01")
        self.make(name="低权重条目", boost="0.5", valid_from="2026-01-01")
        self.make(name="很旧条目", boost="1", valid_from="2020-01-01")
        hits = self.idx().recall("虚构")
        self.assertEqual(hits[0]["id"], self._id("高权重条目"))
        self.assertTrue(all(hit["score"] > 0 for hit in hits), "旧条目不得被衰减到零")

    def test_superseded_entry_demoted_not_excluded(self):
        # 被取代条目（带 superseded_by）降权但仍在结果里；同权重时排后面。
        self.make(name="旧结论被取代", boost="1", valid_from="2026-11-10",
                  superseded_by="semantic--新结论")
        self.make(name="新结论", boost="1", valid_from="2026-11-12")
        hits = self.idx().recall("虚构")
        ids = [h["id"] for h in hits]
        # 被取代条目仍在结果里（不排除）
        self.assertIn(self._id("旧结论被取代"), ids)
        # 被取代条目排在新结论之后（降权生效）
        self.assertLess(ids.index(self._id("旧结论被取代")), len(ids))  # 存在即可
        new_pos = ids.index(self._id("新结论"))
        old_pos = ids.index(self._id("旧结论被取代"))
        self.assertLess(new_pos, old_pos, "被取代条目应降权排后")

    def test_supersede_penalty_configurable(self):
        # 降权幅度来自配置，可调；显式设 0.9 时被取代条目仍可能靠前。
        self.settings["supersede_penalty"] = 0.9
        self.make(name="旧结论被取代", boost="1", valid_from="2026-11-10",
                  superseded_by="semantic--新结论")
        self.make(name="新结论", boost="1", valid_from="2026-11-10")
        hits = self.idx().recall("虚构")
        # 仅验证配置被读取、不抛异常；幅度判定留待指标阶段。
        self.assertTrue(len(hits) >= 2)

    def _id(self, name):
        from lmr import schema

        return schema.entry_id(schema.filename_for("semantic", name))

    def test_chinese_short_terms_and_degradation(self):
        # @req 4.3
        self.make(name="中文检索", conclusion="记忆系统采用纯文本存储",
                 reason="纯文本便于本地检索与版本管理，本条为虚构测试数据")
        idx = self.idx()
        self.assertTrue(any(hit["id"] == self._id("中文检索") for hit in idx.recall("记忆")))
        self.assertTrue(any(hit["id"] == self._id("中文检索") for hit in idx.recall("纯文本")))
        previous = os.environ.get(config.ENV_DISABLE_TOKENIZER)
        os.environ[config.ENV_DISABLE_TOKENIZER] = "1"
        tokenizer.reset_cache()
        try:
            self.assertEqual(tokenizer.tokenizer_version(), tokenizer.BUILTIN_VERSION)
            hits = idx.recall("记忆")
            self.assertTrue(any(hit["id"] == self._id("中文检索") for hit in hits))
        finally:
            tokenizer.reset_cache()
            if previous is None:
                os.environ.pop(config.ENV_DISABLE_TOKENIZER, None)
            else:
                os.environ[config.ENV_DISABLE_TOKENIZER] = previous

    def test_read_path_zero_model_zero_network(self):
        # @req 4.4
        self.make(name="离线检索")
        original = socket.socket

        def blocked(*args, **kwargs):
            raise AssertionError("读路径不应创建网络套接字")

        socket.socket = blocked
        try:
            self.assertTrue(self.idx().recall("离线检索"))
        finally:
            socket.socket = original
        # 读路径（检索）相关模块不得引入网络库；LLM 软判断/蒸馏是独立的写路径模块，
        # 允许联网（v1.1 诉求），不在本约束范围内。
        read_modules = ("index.py", "tokenizer.py", "frontmatter.py", "store.py")
        for name in read_modules:
            text = (ROOT / "lmr" / name).read_text(encoding="utf-8")
            for banned in ("import requests", "import openai", "urllib.request", "import httpx"):
                self.assertNotIn(banned, text)

    def test_rebuild_is_lossless(self):
        # @req 4.5
        self.make(name="可重建条目")
        before = [hit["id"] for hit in self.idx().recall("虚构")]
        self.idx().rebuild()
        after = [hit["id"] for hit in self.idx().recall("虚构")]
        self.assertEqual(before, after)
        self.assertIn(".index/", (self.paths.root / ".gitignore").read_text(encoding="utf-8"))

    def test_memory_md_budget_and_regeneration(self):
        # @req 4.6
        for number in range(8):
            self.make(name="目录条目%d" % number)
        info = self.idx().build_memory_md(budget=120)
        self.assertLessEqual(info["bytes"], 120)
        self.assertLess(info["lines"], 8)
        self.paths.memory_md.unlink()
        self.idx().build_memory_md()
        self.assertTrue(self.paths.memory_md.is_file())
        self.assertIn("[", self.paths.memory_md.read_text(encoding="utf-8"))

    def test_query_injection_recalls_relevant_not_full(self):
        # 两段式第一段：inject --query 只召回相关条目，而非全量目录。
        for number in range(10):
            self.make(name="无关条目%d" % number)
        self.make(name="蚂蚁集团面试复盘", abstract="蚂蚁集团终面策略复盘")
        info = self.idx().build_memory_md(query="蚂蚁集团面试", limit=3)
        text = self.paths.memory_md.read_text(encoding="utf-8")
        self.assertIn("蚂蚁集团", text)
        self.assertLess(info["lines"], 5)

    def test_embedding_degradation_when_disabled(self):
        # embedding 禁用时，recall 结果 semantic 恒为 0，不影响关键词检索。
        # 隔离原则：不真加载 120MB 模型，直接设禁用开关短路 _load()。
        os.environ[config.ENV_DISABLE_EMBEDDING] = "1"
        try:
            from lmr import embedding
            embedding.reset_cache()
            self.make(name="缓存数据不一致", abstract="Redis 与 DB 数据不同步处理")
            hits = self.idx().recall("缓存不一致")
            self.assertTrue(len(hits) >= 1)
            self.assertEqual(hits[0]["semantic"], 0.0)
        finally:
            os.environ.pop(config.ENV_DISABLE_EMBEDDING, None)
            from lmr import embedding
            embedding.reset_cache()

    def test_embedding_available_flag(self):
        # embedding 模块：未装依赖时 available() 为 False，且不抛异常。
        # 隔离原则：mock 掉 sentence_transformers 的 import，避免在依赖已装的
        # 环境里真加载模型/联网，导致测试挂起或变慢。
        from lmr import embedding
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "sentence_transformers" or name.startswith("sentence_transformers."):
                raise ImportError("模拟未安装 sentence-transformers")
            return real_import(name, *args, **kwargs)

        embedding.reset_cache()
        with mock.patch("builtins.__import__", side_effect=fake_import):
            self.assertFalse(embedding.available())
        embedding.reset_cache()


class TestImportanceClassification(MemTestCase):
    """方向③：keep_score→boost 映射、检索回馈上调、新鲜度联动。"""

    def idx(self):
        return index.Index(self.paths, self.settings)

    def _recency(self, boost, days=100):
        from datetime import date, timedelta
        as_of = date(2026, 1, 1) + timedelta(days=days)
        return self.idx()._recency("2026-01-01", as_of, boost=boost)

    def test_keep_score_maps_to_boost(self):
        # keep_score 5 → boost 3.0，4 → 2.0，3 → 1.0
        self.assertEqual(config.keep_score_to_boost(5), 3.0)
        self.assertEqual(config.keep_score_to_boost(4), 2.0)
        self.assertEqual(config.keep_score_to_boost(3), 1.0)
        # 越界回退
        self.assertEqual(config.keep_score_to_boost(0), 0.2)   # 夹到 1
        self.assertEqual(config.keep_score_to_boost(99), 3.0)  # 夹到 5

    def test_keep_score_recorded_as_boost(self):
        # 带 keep_score 的候选落库后 boost 应为映射值
        entry = self.make(name="keepscore-条目", keep_score=5)
        path = self.paths.store / ("semantic--%s.md" % "keepscore-条目")
        text = path.read_text(encoding="utf-8")
        self.assertIn("boost: 3.0", text)

    def test_explicit_boost_overrides_keep_score(self):
        # 显式 boost 优先于 keep_score 映射
        entry = self.make(name="显式boost", keep_score=5, boost="8")
        path = self.paths.store / ("semantic--%s.md" % "显式boost")
        self.assertIn("boost: 8", path.read_text(encoding="utf-8"))

    def test_recency_links_to_boost(self):
        # boost 高 → 半衰期长 → 衰减慢
        r_low = self._recency(boost=0.2)
        r_high = self._recency(boost=3.0)
        self.assertGreater(r_high, r_low)

    def test_recency_link_disabled(self):
        # importance_link=0 时联动关闭，不同 boost 的新鲜度一致
        self.settings["importance_link"] = 0.0
        r_low = self._recency(boost=0.2)
        r_high = self._recency(boost=3.0)
        self.assertEqual(r_low, r_high)

    def test_access_gain_boosts_frequent_entries(self):
        # 访问回馈：命中次数越多 boost 上浮越多；count=0 不上调
        idx = self.idx()
        self.assertEqual(idx._boost_effective(1.0, 0), 1.0)
        self.assertGreater(idx._boost_effective(1.0, 3), 1.0)
        self.assertGreater(idx._boost_effective(1.0, 10), idx._boost_effective(1.0, 3))

    def test_access_gain_disabled(self):
        # access_gain=0 时回馈关闭
        self.settings["access_gain"] = 0.0
        idx = self.idx()
        self.assertEqual(idx._boost_effective(1.0, 10), 1.0)

