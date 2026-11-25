"""章节抽取与复核清单（lmr.migrate 抽取部分）单元测试。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pytest

from lmr import migrate

pytestmark = pytest.mark.unit


KNOWLEDGE_DOC = """# 标题

## 技术架构

索引分两层：缓存层与原始层。缓存可重建。

## 面试问答

面试官问了三个问题。

## 待遇细节

月薪 35 万，年薪 60 万，总包偏高，另有股票与期权。
"""


class SectionTest(unittest.TestCase):
    def setUp(self):
        self.matcher = migrate.Matcher(migrate.load_rules())

    def test_only_knowledge_sections_kept(self):
        sections = migrate.select_sections(KNOWLEDGE_DOC, self.matcher)
        headings = [h for h, _ in sections]
        self.assertEqual(headings, ["## 技术架构"])

    def test_no_sections_returns_empty(self):
        self.assertEqual(migrate.select_sections("没有二级标题的文档", self.matcher), [])


class StripTest(unittest.TestCase):
    def setUp(self):
        self.matcher = migrate.Matcher(migrate.load_rules())

    def test_amount_paragraph_removed(self):
        text = "第一段讲原理。\n\n月薪 35 万，总包 60 万。\n\n第三段讲实现。"
        kept, removed = migrate.strip_sensitive_paragraphs(text, self.matcher)
        self.assertEqual(removed, 1)
        self.assertIn("第一段讲原理", kept)
        self.assertIn("第三段讲实现", kept)
        self.assertNotIn("35 万", kept)

    def test_concept_only_paragraph_kept(self):
        # 只提「薪资结构」而不含数额，属于知识而非待遇信息
        text = "薪资结构设计要考虑带宽与职级映射的关系。"
        kept, removed = migrate.strip_sensitive_paragraphs(text, self.matcher)
        self.assertEqual(removed, 0)
        self.assertEqual(kept, text)

    def test_paragraph_without_sensitive_words_kept(self):
        text = "索引重建只依赖原始文件。"
        kept, removed = migrate.strip_sensitive_paragraphs(text, self.matcher)
        self.assertEqual((kept, removed), (text, 0))


class ExcerptTest(unittest.TestCase):
    def setUp(self):
        self.matcher = migrate.Matcher(migrate.load_rules())

    def test_excerpt_drops_salary_and_marks_source(self):
        result = migrate.make_excerpt(KNOWLEDGE_DOC, "某原文.md", self.matcher)
        self.assertIn("摘自 某原文.md", result["text"])
        self.assertIn("索引分两层", result["text"])
        self.assertNotIn("面试官", result["text"])
        self.assertNotIn("月薪", result["text"])
        self.assertEqual(result["sections"], 1)
        self.assertGreater(result["kept_chars"], 0)

    def test_empty_excerpt_when_nothing_matches(self):
        result = migrate.make_excerpt("纯求职文档，无知识章节。\n", "纯求职.md", self.matcher)
        self.assertEqual(result["sections"], 0)
        self.assertEqual(result["kept_chars"], 0)

    def test_filename_suffix(self):
        self.assertEqual(migrate.excerpt_filename("04-知识.md"), "04-知识.excerpt.md")
        self.assertEqual(migrate.excerpt_filename("无后缀"), "无后缀.excerpt.md")

    def test_write_excerpt_creates_file(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = migrate.write_excerpt(Path(tmp.name), "原文.md", "内容")
        self.assertTrue(path.is_file())
        self.assertTrue(path.name.endswith(".excerpt.md"))
        self.assertEqual(path.read_text(encoding="utf-8"), "内容")


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.review_path = self.dir / "review.json"
        self.source = self.dir / "高密度原文.md"
        self.source.write_text(KNOWLEDGE_DOC, encoding="utf-8")

    def _refs(self):
        return {
            self.source.name: {
                "tier": "excerpt", "resolved": str(self.source), "hits": 1, "reason": "migrated",
            },
            "干净.md": {"tier": "inline", "resolved": str(self.source), "hits": 1, "reason": "migrated"},
            "丢失.md": {"tier": "broken", "resolved": None, "hits": 1, "reason": "not_found"},
        }

    def test_only_excerpt_items_need_review(self):
        items = migrate.build_review_items(self._refs())
        self.assertEqual([i["source"] for i in items], [self.source.name])
        self.assertFalse(items[0]["approved"])
        self.assertEqual(items[0]["attachment"], "高密度原文.excerpt.md")

    def test_pending_until_approved(self):
        items = migrate.build_review_items(self._refs())
        migrate.save_review(self.review_path, items)
        needed = [i["attachment"] for i in items]
        self.assertEqual(migrate.pending_reviews(self.review_path, needed), needed)

        data = json.loads(self.review_path.read_text(encoding="utf-8"))
        for item in data["items"]:
            item["approved"] = True
        self.review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(migrate.pending_reviews(self.review_path, needed), [])

    def test_rebuild_keeps_existing_approval(self):
        items = migrate.build_review_items(self._refs())
        migrate.save_review(self.review_path, items)
        data = json.loads(self.review_path.read_text(encoding="utf-8"))
        for item in data["items"]:
            item["approved"] = True
        self.review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        fresh = migrate.build_review_items(self._refs())
        migrate.save_review(self.review_path, fresh)
        self.assertTrue(fresh[0]["approved"])
