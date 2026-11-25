"""迁移包的筛选与引用闭包：决定「带哪些记忆、带哪些原文」。

只做判断，不做打包。打包与加密在 `migrate_pack.py`，两者分开是为了让
dry-run 能在不接触加密、不写任何文件的前提下，把「会带走什么」算清楚。

筛选原则：自动判定负责把绝大多数条目分对，边界条目交给人确认。凡是
「被归为工作类、但摘要里出现公司名或职级」的，一律进待确认清单而不是
直接入包——关键词法在这一类上会误判（面试备战内容常写公司名却不写
「面试」二字）。
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import frontmatter
from .errors import ValidationError

# 求职语境：命中即归入求职类。
JOB_PATTERNS = [
    "面试", "interview", "offer", "薪资", "简历", "投递", "离职", "resign",
    "招聘", "背调", "谈薪", "求职", "猎头", "岗位", "入职", "跳槽", "职业规划",
    "终面", "一面", "二面", "三面", "hr", "jd", "hc",
]

# 公司名：出现在工作类摘要里，说明可能是「以工作口吻写的求职内容」。
COMPANY_PATTERNS = [
    "蚂蚁", "阿里", "腾讯", "网易", "赛力斯", "b站", "bilibili", "字节",
    "美团", "拼多多", "滴滴", "快手", "小米", "华为", "京东", "百度", "携程",
]

# 职级：与公司名同类，是边界信号。
LEVEL_PATTERNS = [r"\bP[5-9]\b", r"\bP1[0-2]\b", r"职级", r"定级"]

# 金额/待遇：抽取件里要整段剔除的信号。
SENSITIVE_PATTERNS = [
    "月薪", "年薪", "总包", "package", "offer", "薪资", "工资", "涨薪",
    "谈薪", "base", "股票", "期权", "签字费", "职级", "定级",
]

# 求职语境：判断「这份原文干不干净」要比金额更宽——通篇面试问答的文档
# 即使一处金额都没提，也不该整篇带进公司设备。与 SENSITIVE_PATTERNS 分开：
# 后者决定「删哪些段落」，前者决定「这份文件还能不能整篇带」。
JOB_CONTEXT_PATTERNS = SENSITIVE_PATTERNS + [
    "面试", "面试官", "简历", "背调", "离职", "HR", "hr", "猎头",
    "投递", "复试", "终面", "口头 offer", r"\bP[5-9]\b", "职级", "定级",
]

# 知识类章节标题：抽取时保留。
KNOWLEDGE_PATTERNS = [
    "知识", "方法论", "技术", "架构", "原理", "对比", "选型", "工具",
    "框架", "概念", "扫盲", "方案", "设计", "实践",
]

# 代码/工程文档被误当成「原文」时直接排除，没有迁移价值。
SKIP_BASENAMES = {
    "agents.md", "claude.md", "readme.md", "spec.md", "proposal.md",
    "design.md", "tasks.md", "changelog.md",
}

DEFAULT_RULES = {
    "profile": "work",
    "job_patterns": JOB_PATTERNS,
    "company_patterns": COMPANY_PATTERNS,
    "level_patterns": LEVEL_PATTERNS,
    "sensitive_patterns": SENSITIVE_PATTERNS,
    "job_context_patterns": JOB_CONTEXT_PATTERNS,
    "knowledge_patterns": KNOWLEDGE_PATTERNS,
    "skip_basenames": sorted(SKIP_BASENAMES),
    # 敏感词不超过这个次数，视为干净原文，整篇带入。
    "inline_max_sensitive": 2,
    # 知识章节占比与绝对字数双门槛，避免「占比高但只有几百字」也去抽。
    "excerpt_min_ratio": 0.25,
    "excerpt_min_chars": 1500,
    # 原文搜索根；空表示用默认根（数据目录上级 + ~/WorkBuddy）。
    "search_roots": [],
}


def load_rules(path=None) -> dict:
    """读取筛选规则；未指定或文件不存在时用默认档。

    只做浅合并：给定的键覆盖默认值，未给的键沿用默认。规则文件损坏要明确
    报错——静默回落到默认档会让「按你的规则筛」变成「按我以为的规则筛」；
    而文件不存在属正常情形（多数用户不写规则文件），回落默认档。
    """
    rules = dict(DEFAULT_RULES)
    if not path:
        return rules
    path = Path(path)
    if not path.is_file():
        return rules
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError("筛选规则文件无法解析：%s" % path) from exc
    if not isinstance(data, dict):
        raise ValidationError("筛选规则文件的顶层结构必须是对象")
    rules.update(data)
    return rules


def _compile(patterns) -> re.Pattern:
    if not patterns:
        return re.compile(r"(?!x)x")  # 永不匹配
    return re.compile("|".join("(?:%s)" % p for p in patterns), re.IGNORECASE)


class Matcher:
    """把规则里的模式一次编译好，避免逐条重复编译。"""

    def __init__(self, rules):
        self.job = _compile(rules.get("job_patterns"))
        self.company = _compile(rules.get("company_patterns"))
        self.level = _compile(rules.get("level_patterns"))
        self.sensitive = _compile(rules.get("sensitive_patterns"))
        self.job_context = _compile(rules.get("job_context_patterns"))
        self.knowledge = _compile(rules.get("knowledge_patterns"))
        self.skip = {s.lower() for s in rules.get("skip_basenames") or []}
        self.inline_max_sensitive = int(rules.get("inline_max_sensitive", 2))
        self.excerpt_min_ratio = float(rules.get("excerpt_min_ratio", 0.25))
        self.excerpt_min_chars = int(rules.get("excerpt_min_chars", 1500))


def read_entries(paths) -> list:
    """读取活跃记忆（归档不参与迁移：它是过期版本，不是当前结论）。"""
    entries = []
    for path in sorted(paths.store.glob("*.md")):
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            continue
        meta, body = frontmatter.parse(raw)
        entries.append({
            "id": meta.get("id") or path.stem,
            "filename": path.name,
            "path": path,
            "meta": meta,
            "body": body,
            "abstract": (meta.get("abstract") or ""),
        })
    return entries


def classify(entry, matcher: Matcher) -> str:
    """返回 'job' 或 'work'。只看摘要与文件名，不看正文。"""
    haystack = "%s %s" % (entry["abstract"], entry["filename"])
    return "job" if matcher.job.search(haystack) else "work"


def is_boundary(entry, matcher: Matcher) -> bool:
    """工作类但出现公司名/职级：可能是以工作口吻写的求职内容，需人确认。"""
    haystack = "%s %s" % (entry["abstract"], entry["filename"])
    return bool(matcher.company.search(haystack) or matcher.level.search(haystack))


def build_plan(paths, rules=None, approved_ids=None) -> dict:
    """产出筛选计划。不写盘、不加密、不改任何文件。"""
    rules = rules or load_rules()
    matcher = Matcher(rules)
    approved = set(approved_ids or [])
    entries = read_entries(paths)

    included, excluded, pending = [], [], []
    for entry in entries:
        kind = classify(entry, matcher)
        if kind == "job":
            excluded.append(entry["id"])
            continue
        if is_boundary(entry, matcher) and entry["id"] not in approved:
            pending.append(entry["id"])
            continue
        included.append(entry["id"])

    return {
        "profile": rules.get("profile"),
        "total": len(entries),
        "included": included,
        "excluded_job": excluded,
        "boundary_pending": pending,
        "counts": {
            "total": len(entries),
            "work": len(included) + len(pending),
            "included": len(included),
            "excluded_job": len(excluded),
            "boundary_pending": len(pending),
        },
    }


# ---------------------------------------------------------------------------
# 引用闭包：正文里提到 `.md` 的，要么带过去，要么明确记成断链。
# ---------------------------------------------------------------------------

_REF_RE = re.compile(r"[^\s（）()「」【】《》\|，。；:：]+\.md")
_TRIM = "《`\"'“”‘’<>[]【】"


def parse_refs(body: str) -> list:
    """从正文提取外部文档引用，去重后按出现顺序返回。"""
    seen, refs = set(), []
    for match in _REF_RE.findall(body or ""):
        ref = match.strip().strip(_TRIM)
        if not ref or ref in seen:
            continue
        seen.add(ref)
        refs.append(ref)
    return refs


def default_roots(paths, rules=None) -> list:
    """原文搜索根：规则里给了就用，否则用数据目录上级与工作区默认位置。"""
    rules = rules or {}
    configured = rules.get("search_roots") or []
    if configured:
        return [Path(p).expanduser() for p in configured]
    roots = [paths.root.parent]
    # 导入后附件落在数据目录内：引用要能在这里被找到，否则迁移完仍全是断链。
    attachments = Path(paths.root) / "attachments"
    if attachments.is_dir():
        roots.append(attachments)
    workspace = Path.home() / "WorkBuddy"
    if workspace.is_dir():
        roots.append(workspace)
    return roots


def index_roots(roots) -> dict:
    """把搜索根下的文件名建索引，键为小写 basename。

    只建索引不读内容：后面按需读，避免为定位一次就扫全库全文。
    跳过 .git / node_modules 等目录，避免在用户主目录上走出几十万文件。
    """
    index = {}
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", ".index"}
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
            for name in filenames:
                if not name.lower().endswith(".md"):
                    continue
                index.setdefault(name.lower(), Path(dirpath) / name)
    return index


def _knowledge_chars(text: str, matcher: Matcher) -> int:
    """统计知识类章节的字数（按二级标题切段）。"""
    parts = re.split(r"(?m)^(## .*)$", text)
    total = 0
    for i in range(1, len(parts), 2):
        if matcher.knowledge.search(parts[i]):
            total += len(parts[i + 1]) if i + 1 < len(parts) else 0
    return total


def tier_for(text: str, filename: str, matcher: Matcher) -> str:
    """决定一份原文怎么处理：inline / excerpt / broken。"""
    if filename.lower() in matcher.skip:
        return "broken"
    # 干净度用「求职语境」判，不只看金额：通篇面试问答的文档一处金额都没有，
    # 也不等于可以整篇带进公司设备。
    dirty_hits = len(matcher.job_context.findall(text))
    if dirty_hits <= matcher.inline_max_sensitive:
        return "inline"
    knowledge = _knowledge_chars(text, matcher)
    ratio = knowledge / len(text) if text else 0.0
    if ratio >= matcher.excerpt_min_ratio and knowledge >= matcher.excerpt_min_chars:
        return "excerpt"
    return "broken"


def resolve_refs(entries, paths, rules=None, index=None) -> dict:
    """把引用解析成三档，返回 {ref: {tier, resolved, hits, reason}}。

    `index` 可传入已建好的 basename 索引，便于多次调用复用。
    """
    rules = rules or load_rules()
    matcher = Matcher(rules)
    if index is None:
        index = index_roots(default_roots(paths, rules))

    refs = {}
    for entry in entries:
        for ref in parse_refs(entry["body"]):
            record = refs.get(ref)
            if record is None:
                record = refs[ref] = {
                    "tier": "broken", "resolved": None, "hits": 0, "reason": "",
                }
            record["hits"] += 1
            if record["resolved"]:
                continue
            target = index.get(Path(ref).name.lower())
            if target is None:
                record["reason"] = "not_found"
                continue
            try:
                text = Path(target).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                record["reason"] = "unreadable"
                continue
            tier = tier_for(text, Path(target).name, matcher)
            record["resolved"] = str(target)
            record["tier"] = tier
            record["reason"] = "migrated" if tier != "broken" else "not_migrated"
    return refs


def refs_summary(refs: dict) -> dict:
    """按档位统计，供 dry-run 打印。"""
    counts = {"inline": 0, "excerpt": 0, "broken": 0}
    for record in refs.values():
        counts[record["tier"]] = counts.get(record["tier"], 0) + 1
    return counts


def write_refs(path, refs: dict) -> Path:
    """把引用清单写成 JSON，供导入后查询断链。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": "lmr-refs/1",
        "counts": refs_summary(refs),
        "refs": refs,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 章节抽取：把「知识密度高但夹着求职内容」的原文压成可迁移的片段。
#
# 两道过滤叠加使用：
# 1) 按标题挑章节——只留知识类，整段丢掉面试记录、岗位对比；
# 2) 按段落剔金额——因为知识密度最高的那份恰好含最多薪资信息，只按标题切
#    会把薪资整段带过去。剔除以「段落」为单位，避免留下半句话。
# ---------------------------------------------------------------------------

_AMOUNT_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:万|w|W|k|K|元|块|%)")

# 「待遇本体」词：即使没写具体数额，出现两个以上也说明这段在谈条件，不是谈方法。
_CORE_TREATMENT_RE = re.compile(r"月薪|年薪|总包|package|offer|签字费|期权|股票|base", re.IGNORECASE)

EXCERPT_SUFFIX = ".excerpt.md"


def select_sections(text: str, matcher: Matcher) -> list:
    """按二级标题挑出知识类章节，返回 [(heading, body)]。"""
    parts = re.split(r"(?m)^(## .*)$", text)
    kept = []
    for i in range(1, len(parts), 2):
        heading = parts[i].strip()
        body = parts[i + 1] if i + 1 < len(parts) else ""
        if matcher.knowledge.search(heading):
            kept.append((heading, body))
    return kept


def _is_sensitive_paragraph(paragraph: str, matcher: Matcher) -> bool:
    """段内带数额且含敏感词，或同时出现多个「待遇本体」词，即整段剔除。

    只讨论概念（如「薪资结构设计要考虑职级映射」）而没有任何数额的段落保留
    ——那是知识，不是待遇信息。
    """
    hits = len(matcher.sensitive.findall(paragraph))
    if hits == 0:
        return False
    if _AMOUNT_RE.search(paragraph):
        return True
    return bool(_CORE_TREATMENT_RE.search(paragraph)) and hits >= 2


def strip_sensitive_paragraphs(text: str, matcher: Matcher):
    """按段落剔除敏感内容，返回 (保留后的文本, 剔除段数)。

    以空行分段，保留原有段落顺序与空行结构，便于人读与复核。
    """
    paragraphs = re.split(r"(\n\s*\n)", text)
    kept, removed = [], 0
    for chunk in paragraphs:
        if not chunk.strip() or chunk.isspace():
            kept.append(chunk)
            continue
        if _is_sensitive_paragraph(chunk, matcher):
            removed += 1
            continue
        kept.append(chunk)
    return "".join(kept), removed


def make_excerpt(text: str, source_name: str, matcher: Matcher) -> dict:
    """生成一份抽取件，返回内容与统计。

    返回的 text 已是可直接落盘的最终内容（带来源标注，不含敏感段落）。
    """
    sections = select_sections(text, matcher)
    kept_chars, removed_total, bodies = 0, 0, []
    for heading, body in sections:
        cleaned, removed = strip_sensitive_paragraphs(body, matcher)
        removed_total += removed
        kept_chars += len(cleaned.strip())
        bodies.append("%s\n\n%s" % (heading, cleaned.strip()))
    header = "> 摘自 %s（仅保留知识类章节，已按段落剔除金额信息）\n" % source_name
    content = header + ("\n\n" + "\n\n".join(bodies) if bodies else "")
    return {
        "source": source_name,
        "text": content,
        "kept_chars": kept_chars,
        "removed_paragraphs": removed_total,
        "sections": len(sections),
    }


def excerpt_filename(source_name: str) -> str:
    """抽取件文件名：原名去 `.md` 后加 `.excerpt.md`，与整篇原文区分。"""
    stem = source_name[:-3] if source_name.lower().endswith(".md") else source_name
    return stem + EXCERPT_SUFFIX


def write_excerpt(attachments_dir, source_name: str, content: str) -> Path:
    """把抽取件写进附件目录。"""
    attachments_dir = Path(attachments_dir)
    attachments_dir.mkdir(parents=True, exist_ok=True)
    path = attachments_dir / excerpt_filename(source_name)
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 复核清单：抽取件必须被人看过才能进包。
#
# 目的不是「多一道手续」，而是承认一件事：自动剔除只能保证金额被删掉，
# 不能保证剩下的段落里没有可识别的公司、团队、人名。这一步只能人来过。
# ---------------------------------------------------------------------------

REVIEW_FILE = "review.json"


def build_review_items(refs: dict, rules=None, matcher: Matcher | None = None) -> list:
    """为所有 excerpt 档引用生成待复核条目（已生成过的尽量复用统计）。"""
    matcher = matcher or Matcher(rules or load_rules())
    items = []
    for ref, record in sorted(refs.items()):
        if record.get("tier") != "excerpt" or not record.get("resolved"):
            continue
        target = Path(record["resolved"])
        try:
            text = target.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        excerpt = make_excerpt(text, target.name, matcher)
        items.append({
            "source": target.name,
            "origin": str(target),
            "attachment": excerpt_filename(target.name),
            "kept_chars": excerpt["kept_chars"],
            "removed_paragraphs": excerpt["removed_paragraphs"],
            "sections": excerpt["sections"],
            "approved": False,
        })
    return items


def load_review(path) -> dict:
    """读取复核清单；不存在返回空结构。"""
    path = Path(path)
    if not path.is_file():
        return {"format": "lmr-review/1", "items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError("复核清单无法解析：%s" % path) from exc
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValidationError("复核清单结构不符合要求：%s" % path)
    return data


def save_review(path, items) -> Path:
    """写复核清单。已存在且已批准的条目，其批准状态按 attachment 名保留。"""
    path = Path(path)
    approved = {i.get("attachment") for i in load_review(path)["items"] if i.get("approved")}
    for item in items:
        if item.get("attachment") in approved:
            item["approved"] = True
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"format": "lmr-review/1", "items": items}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return path


def pending_reviews(path, needed: list) -> list:
    """返回仍需复核的附件名：本次要产出、但清单里未批准的。"""
    review = load_review(path)
    approved = {i.get("attachment") for i in review["items"] if i.get("approved")}
    return [name for name in needed if name not in approved]
