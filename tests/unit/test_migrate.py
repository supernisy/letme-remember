"""筛选与引用闭包（lmr.migrate）单元测试。"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pytest

from lmr import migrate
from lmr.errors import ValidationError
from tests.base import MemTestCase

pytestmark = pytest.mark.unit


class RulesTest(unittest.TestCase):
    def test_missing_file_falls_back_to_default(self):
        rules = migrate.load_rules("/nonexistent/rules.json")
        self.assertEqual(rules["profile"], "work")
        self.assertTrue(rules["job_patterns"])

    def test_file_overrides_selected_keys(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "rules.json"
        path.write_text(json.dumps({"profile": "custom", "inline_max_sensitive": 0}), encoding="utf-8")
        rules = migrate.load_rules(path)
        self.assertEqual(rules["profile"], "custom")
        self.assertEqual(rules["inline_max_sensitive"], 0)
        self.assertTrue(rules["company_patterns"])  # 未覆盖的键沿用默认

    def test_corrupted_file_raises(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "rules.json"
        path.write_text("{oops", encoding="utf-8")
        with self.assertRaises(ValidationError):
            migrate.load_rules(path)


class ClassifyTest(MemTestCase):
    def test_interview_content_goes_to_job(self):
        self.make(name="某公司终面复盘", abstract="某公司终面流程与问题记录")
        plan = migrate.build_plan(self.paths)
        self.assertEqual(plan["counts"]["excluded_job"], 1)
        self.assertEqual(plan["counts"]["included"], 0)

    def test_plain_work_content_is_included(self):
        self.make(name="索引重建流程", abstract="索引重建的分层与缓存策略")
        plan = migrate.build_plan(self.paths)
        self.assertEqual(plan["counts"]["included"], 1)

    def test_company_mention_without_interview_is_boundary(self):
        self.make(name="某公司内部方案调研", abstract="蚂蚁知识库的检索架构调研")
        plan = migrate.build_plan(self.paths)
        self.assertEqual(plan["counts"]["boundary_pending"], 1)
        self.assertEqual(plan["counts"]["included"], 0)

    def test_approved_boundary_enters_package(self):
        result = self.make(name="某公司内部方案调研", abstract="蚂蚁知识库的检索架构调研")
        entry_id = result["id"] if isinstance(result, dict) else result
        plan = migrate.build_plan(self.paths, approved_ids=[entry_id])
        self.assertEqual(plan["counts"]["included"], 1)
        self.assertEqual(plan["counts"]["boundary_pending"], 0)

    def test_work_total_counts_boundary(self):
        self.make(name="普通条一", abstract="索引重建的分层策略")
        self.make(name="某公司内部方案", abstract="蚂蚁知识库调研")
        plan = migrate.build_plan(self.paths)
        self.assertEqual(plan["counts"]["work"], 2)


class RefParseTest(unittest.TestCase):
    def test_dedup_and_punctuation(self):
        body = "详见《job-search/02-复盘.md》，另见 04-知识｜弹药库.md。还有 job-search/02-复盘.md"
        self.assertEqual(
            migrate.parse_refs(body),
            ["job-search/02-复盘.md", "04-知识｜弹药库.md"],
        )

    def test_multiple_refs_on_one_line(self):
        body = "参考 a.md 与 b.md 两份材料"
        self.assertEqual(migrate.parse_refs(body), ["a.md", "b.md"])

    def test_no_refs(self):
        self.assertEqual(migrate.parse_refs("纯结论，没有引用"), [])


class TierTest(unittest.TestCase):
    def setUp(self):
        self.matcher = migrate.Matcher(migrate.load_rules())

    def test_clean_text_is_inline(self):
        text = "## 结论\n\n索引重建只依赖缓存。\n\n## 理由\n\n因为可从原始文件重建。\n"
        self.assertEqual(migrate.tier_for(text, "干净文档.md", self.matcher), "inline")

    def test_sensitive_with_knowledge_sections_is_excerpt(self):
        body = "\n".join(["薪资 月薪 年薪 总包 offer 职级 定级 base 股票 期权"] * 3)
        text = ("## 技术架构\n\n" + "架构原理与选型对比。" * 200 + "\n\n## 谈薪记录\n\n" + body + "\n")
        self.assertEqual(migrate.tier_for(text, "高密度.md", self.matcher), "excerpt")

    def test_sensitive_without_knowledge_is_broken(self):
        text = "薪资 月薪 年薪 总包 offer 职级 定级\n" * 5
        self.assertEqual(migrate.tier_for(text, "纯求职.md", self.matcher), "broken")

    def test_engineering_docs_are_skipped(self):
        text = "## 技术架构\n\n架构原理。" * 200
        self.assertEqual(migrate.tier_for(text, "AGENTS.md", self.matcher), "broken")


class ResolveTest(MemTestCase):
    def setUp(self):
        super().setUp()
        self.docs = Path(self.tmp.name) / "docs"
        self.docs.mkdir()
        self.addCleanup(lambda: None)

    def test_missing_ref_marked_not_found(self):
        self.make(name="引用外部文档", abstract="检索架构说明", reason="见 lost/不存在.md 的说明")
        entries = migrate.read_entries(self.paths)
        refs = migrate.resolve_refs(entries, self.paths, index={})
        self.assertIn("lost/不存在.md", refs)
        self.assertEqual(refs["lost/不存在.md"]["tier"], "broken")
        self.assertEqual(refs["lost/不存在.md"]["reason"], "not_found")

    def test_located_clean_ref_is_inline(self):
        target = self.docs / "架构说明.md"
        target.write_text("## 结论\n\n索引重建可离线完成。\n", encoding="utf-8")
        self.make(name="引用外部文档", abstract="检索架构说明", reason="见 架构说明.md 的说明")
        entries = migrate.read_entries(self.paths)
        refs = migrate.resolve_refs(entries, self.paths, index={"架构说明.md": target})
        self.assertEqual(refs["架构说明.md"]["tier"], "inline")
        self.assertEqual(refs["架构说明.md"]["reason"], "migrated")

    def test_summary_and_write(self):
        refs = {
            "a.md": {"tier": "inline", "resolved": "/x/a.md", "hits": 2, "reason": "migrated"},
            "b.md": {"tier": "excerpt", "resolved": "/x/b.md", "hits": 1, "reason": "migrated"},
            "c.md": {"tier": "broken", "resolved": None, "hits": 3, "reason": "not_found"},
        }
        self.assertEqual(migrate.refs_summary(refs), {"inline": 1, "excerpt": 1, "broken": 1})
        out = migrate.write_refs(Path(self.tmp.name) / "refs.json", refs)
        payload = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(payload["format"], "lmr-refs/1")
        self.assertEqual(payload["counts"]["broken"], 1)


class DefaultRootsTest(MemTestCase):
    def test_attachments_included_once_created(self):
        roots = migrate.default_roots(self.paths, {})
        self.assertIn(Path(self.paths.root).parent, [Path(r) for r in roots])
        Path(self.paths.attachments).mkdir(parents=True, exist_ok=True)
        roots = migrate.default_roots(self.paths, {})
        self.assertIn(Path(self.paths.attachments), [Path(r) for r in roots])


class SourceUntouchedTest(MemTestCase):
    def _digest(self):
        return {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(self.paths.store.glob("*.md"))
        }

    def test_plan_and_resolve_do_not_modify_sources(self):
        self.make(name="条目甲", abstract="索引重建的分层策略")
        self.make(name="条目乙", abstract="某公司终面复盘")
        before = self._digest()
        plan = migrate.build_plan(self.paths)
        entries = migrate.read_entries(self.paths)
        migrate.resolve_refs(entries, self.paths, index={})
        migrate.write_refs(Path(self.tmp.name) / "refs.json", {})
        self.assertEqual(before, self._digest())
        self.assertEqual(plan["counts"]["total"], 2)
