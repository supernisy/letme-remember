"""可重建的 SQLite 索引与中文检索（design D6 / D10）。

真相源是 Markdown 文件；这里的库只是缓存，删掉整个 .index/ 也不丢知识。
读路径只用标准库与本地分词词典：零大模型调用、零网络依赖。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import frontmatter, schema, tokenizer
from . import embedding as _emb
from . import config
from .errors import InternalError

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
  k TEXT PRIMARY KEY,
  v TEXT
);
CREATE TABLE IF NOT EXISTS memories (
  id TEXT PRIMARY KEY,
  path TEXT NOT NULL,
  hash TEXT NOT NULL,
  name TEXT, abstract TEXT, type TEXT, boost REAL,
  created TEXT, updated TEXT, valid_from TEXT, invalid_at TEXT,
  superseded_by TEXT, author TEXT, host TEXT, provenance TEXT,
  applicability TEXT,
  app_audience TEXT, app_scenario TEXT, app_time TEXT, app_precondition TEXT,
  body TEXT, seg TEXT, archived INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
  id UNINDEXED, seg, abstract, body, tokenize='unicode61'
);
CREATE TABLE IF NOT EXISTS vec (
  rowid INTEGER PRIMARY KEY,
  dim INTEGER NOT NULL,
  vec BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS access (
  id TEXT PRIMARY KEY,
  count INTEGER DEFAULT 0,
  last_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS trace (
  trace_id TEXT PRIMARY KEY,
  source_file TEXT NOT NULL,
  chunk_range TEXT,
  llm_model TEXT,
  llm_temperature REAL,
  raw_candidate_json TEXT,
  approved_by TEXT,
  approval_decision TEXT,
  stored_memory_id TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);
"""


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _as_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        return None


class Index:
    def __init__(self, paths, settings):
        self.paths = paths
        self.settings = settings

    def _connect(self):
        self.paths.index.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.paths.db))
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA_SQL)
        # 表结构迁移：旧库的 memories 表缺 host/applicability 列时重建。
        cols = [r[1] for r in conn.execute("PRAGMA table_info(memories)").fetchall()]
        if ("host" not in cols or "applicability" not in cols
            or "deleted" not in cols or "app_audience" not in cols):
            conn.execute("DROP TABLE memories")
            conn.execute("DROP TABLE IF EXISTS fts")
            conn.execute("DROP TABLE IF EXISTS vec")
            conn.executescript(SCHEMA_SQL)
        return conn

    def _connect_readonly(self):
        """只读连接（mode=ro）：不建表、不迁移、不写盘。

        供每轮自动召回这类挂在输入路径上的读调用使用：数据库不存在时明确报错，
        而不是隐式创建一个空库；只读挂载或沙箱受限时也能正常查询。
        """
        if not self.paths.db.is_file():
            raise InternalError("索引不存在，无法只读检索；请先运行 rebuild")
        conn = sqlite3.connect(self.paths.db.as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def _meta(self, conn, key):
        row = conn.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return row["v"] if row else None

    def _set_meta(self, conn, key, value):
        conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)", (key, str(value)))

    def _fts_replace(self, conn, rowid, entry_id, seg, abstract, body):
        conn.execute("DELETE FROM fts WHERE rowid=?", (rowid,))
        conn.execute(
            "INSERT INTO fts(rowid, id, seg, abstract, body) VALUES (?, ?, ?, ?, ?)",
            (rowid, entry_id, seg, abstract, body),
        )

    def _vec_replace(self, conn, rowid, entry_id, abstract, body):
        """按需向量化一条记忆（语义能力不可用时跳过，删旧向量保持干净）。"""
        if not self._embedding_on():
            conn.execute("DELETE FROM vec WHERE rowid=?", (rowid,))
            return
        text = " ".join([entry_id, abstract or "", (body or "")[:2000]])
        vecs = _emb.embed(text)
        if vecs is None or len(vecs) == 0:
            conn.execute("DELETE FROM vec WHERE rowid=?", (rowid,))
            return
        blob = _emb.vector_blob(vecs[0])
        conn.execute("DELETE FROM vec WHERE rowid=?", (rowid,))
        conn.execute(
            "INSERT INTO vec(rowid, dim, vec) VALUES (?, ?, ?)",
            (rowid, len(vecs[0]), blob),
        )

    def _embedding_on(self):
        """语义检索是否启用（配置开关 + 环境开关 + 依赖可用）。"""
        if os.environ.get(config.ENV_DISABLE_EMBEDDING) == "1":
            return False
        if not self.settings.get("embedding_enabled", True):
            return False
        return _emb.available()

    def _semantic_scores(self, query, rowids, readonly=False):
        """对给定 rowids 计算与 query 的余弦相似度（已归一化向量 → 点积）。

        只读召回时用只读连接取向量，避免 _connect() 的建表脚本触发写库。
        """
        conn = self._connect_readonly() if readonly else self._connect()
        try:
            qv = _emb.embed(query)
            if qv is None:
                return {}
            qv = qv[0]
            import numpy as np
            scores = {}
            placeholders = ",".join("?" * len(rowids)) if rowids else ""
            if not rowids:
                return {}
            for row in conn.execute(
                "SELECT rowid, vec FROM vec WHERE rowid IN (%s)" % placeholders,
                tuple(rowids),
            ):
                blob = row["vec"]
                dim = len(blob) // 4
                v = _emb.vector_from_blob(blob, dim)
                if len(v) != len(qv):
                    continue
                scores[row["rowid"]] = float(np.dot(qv, v))
            return scores
        finally:
            conn.close()

    def embed_all(self):
        """全量向量化：把 memories 里所有未向量化的行补上向量。"""
        if not self._embedding_on():
            return {"embedded": 0, "note": "embedding 不可用（依赖未装或已禁用）"}
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT m.rowid, m.id, m.abstract, m.body FROM memories m "
                "LEFT JOIN vec v ON v.rowid = m.rowid WHERE v.rowid IS NULL"
            ).fetchall()
            for row in rows:
                self._vec_replace(conn, row["rowid"], row["id"], row["abstract"], row["body"])
            conn.commit()
            return {"embedded": len(rows), "model": _emb.model_name()}
        finally:
            conn.close()

    def sync(self, force=False):
        """按内容哈希增量同步；分词器版本变化或 schema 版本变化时自动全量重建。"""
        version = tokenizer.tokenizer_version()
        conn = self._connect()
        stats = {"added": 0, "updated": 0, "skipped": 0, "removed": 0}
        try:
            # schema 版本：memories 表新增 host/applicability 列后，旧库缺列需重建。
            schema_ver = "4"  # v4：加 applicability 四槽列（方向①）
            if force or self._meta(conn, "schema_version") != schema_ver:
                conn.execute("DELETE FROM fts")
                conn.execute("DELETE FROM memories")
                conn.execute("DELETE FROM vec")
                self._set_meta(conn, "schema_version", schema_ver)
                force = True
            if force or self._meta(conn, "tokenizer_version") != version:
                conn.execute("DELETE FROM fts")
                conn.execute("DELETE FROM memories")
                force = True
            seen = set()
            for path in self.paths.memory_files():
                content = path.read_text(encoding="utf-8")
                digest = _hash(content)
                entry_id = schema.entry_id(path.name)
                seen.add(entry_id)
                existing = conn.execute(
                    "SELECT rowid, hash FROM memories WHERE id=?", (entry_id,)
                ).fetchone()
                if not force and existing and existing["hash"] == digest:
                    stats["skipped"] += 1
                    continue
                meta, body = frontmatter.parse(content)
                seg = tokenizer.segment(" ".join([meta["name"], meta["abstract"], body]))
                applicability_json = json.dumps(
                    frontmatter.meta_to_applicability(meta), ensure_ascii=False
                )
                app_parsed = json.loads(applicability_json) if applicability_json else {}
                values = (
                    entry_id, str(path), digest, meta["name"], meta["abstract"], meta["type"],
                    float(meta["boost"] or 1.0), meta["created"], meta["updated"],
                    meta["valid_from"], meta["invalid_at"], meta["superseded_by"],
                    meta["author"], meta["host"], "|".join(meta["provenance"]),
                    applicability_json,
                    (app_parsed.get("audience") or "").strip(),
                    (app_parsed.get("scenario") or "").strip(),
                    (app_parsed.get("time") or "").strip(),
                    (app_parsed.get("precondition") or "").strip(),
                    body, seg,
                    1 if path.parent == self.paths.archive else 0,
                    1 if meta.get("deleted") in ("true", "1") else 0,
                )
                if existing:
                    rowid = existing["rowid"]
                    conn.execute(
                        "UPDATE memories SET path=?, hash=?, name=?, abstract=?, type=?, boost=?, "
                        "created=?, updated=?, valid_from=?, invalid_at=?, superseded_by=?, "
                        "author=?, host=?, provenance=?, applicability=?, "
                        "app_audience=?, app_scenario=?, app_time=?, app_precondition=?, "
                        "body=?, seg=?, archived=?, deleted=? WHERE rowid=?",
                        values[1:] + (rowid,),
                    )
                    stats["updated"] += 1
                else:
                    cursor = conn.execute(
                        "INSERT INTO memories(id, path, hash, name, abstract, type, boost, "
                        "created, updated, valid_from, invalid_at, superseded_by, author, host, "
                        "provenance, applicability, app_audience, app_scenario, app_time, app_precondition, "
                        "body, seg, archived, deleted) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        values,
                    )
                    rowid = cursor.lastrowid
                    stats["added"] += 1
                self._fts_replace(conn, rowid, entry_id, seg, meta["abstract"], body)
                self._vec_replace(conn, rowid, entry_id, meta["abstract"], body)
            stale = [row for row in conn.execute("SELECT rowid, id FROM memories").fetchall()
                     if row["id"] not in seen]
            for row in stale:
                conn.execute("DELETE FROM fts WHERE rowid=?", (row["rowid"],))
                conn.execute("DELETE FROM vec WHERE rowid=?", (row["rowid"],))
                conn.execute("DELETE FROM memories WHERE rowid=?", (row["rowid"],))
                stats["removed"] += 1
            self._set_meta(conn, "tokenizer_version", version)
            conn.commit()
        finally:
            conn.close()
        return stats

    def rebuild(self):
        if self.paths.index.exists():
            shutil.rmtree(self.paths.index)
        return self.sync(force=True)

    def _recency(self, valid_from, as_of, boost=None):
        base = float(self.settings.get("recency_decay_base", 0.5))
        half_life = float(self.settings.get("recency_half_life_days", 90.0))
        floor = float(self.settings.get("recency_floor", 0.1))
        # 重要度↔新鲜度联动：boost 越高半衰期越长（衰减越慢）。importance_link=0 时关闭。
        if boost is not None:
            link = float(self.settings.get("importance_link", 0.5))
            norm = float(self.settings.get("boost_norm", 1.0))
            if link > 0:
                half_life = half_life * (1.0 + link * (boost / norm - 1.0))
        start = _as_date(valid_from) or as_of
        age = max(0, (as_of - start).days)
        return max(floor, base ** (age / half_life)) if half_life > 0 else 1.0

    def _access_counts(self, conn):
        """读全部访问计数，返回 {id: count}。空表返回空字典（不额外查询）。"""
        counts = {}
        try:
            for row in conn.execute("SELECT id, count FROM access"):
                counts[row["id"]] = int(row["count"] or 0)
        except Exception:
            pass
        return counts

    def _boost_effective(self, base_boost, access_count):
        """检索回馈：命中次数越多 boost 上浮越多，对数压缩（边际递减）。

        boost_effective = base_boost × (1 + access_gain × log(1 + count))。
        count=0 时 log(1)=0，不上调；access_gain=0 时关闭回馈。
        """
        gain = float(self.settings.get("access_gain", 0.2))
        if gain <= 0 or access_count <= 0:
            return base_boost
        import math
        return base_boost * (1.0 + gain * math.log(1.0 + access_count))

    def recall(self, query, as_of=None, type_filter=None, limit=None, readonly=False):
        """返回按 相关度 × 权重 × 新鲜度 排序的摘要列表。

        相关度 = 关键词(BM25 + 子串) 与 语义(余弦) 的融合（RRF）。
        语义不可用时自动退化为纯关键词，不影响结果可用性。

        readonly=True（或 LMR_READONLY=1）走纯读路径：mode=ro 打开索引、
        跳过 sync()、不写访问计数；LMR_SKIP_ACCESS_LOG=1 只跳过访问计数。
        """
        if os.environ.get(config.ENV_READONLY) == "1":
            readonly = True
        skip_access = readonly or os.environ.get(config.ENV_SKIP_ACCESS_LOG) == "1"
        if not readonly:
            self.sync()
        as_of_date = _as_date(as_of) if as_of else date.today()
        if as_of_date is None:
            raise InternalError("as-of 日期非法")
        historical = as_of is not None
        limit = int(self.settings.get("max_results", 20)) if limit is None else int(limit)
        conn = self._connect_readonly() if readonly else self._connect()
        try:
            relevance = {}
            terms = tokenizer.query_terms(query)
            if terms:
                expression = " OR ".join('"%s"' % term.replace('"', '""') for term in terms)
                for row in conn.execute(
                    "SELECT rowid, bm25(fts) AS rank FROM fts WHERE fts MATCH ?", (expression,)
                ):
                    relevance[row["rowid"]] = 1.0 + max(0.0, -float(row["rank"]))
            # 两字短词子串兜底：即使分词口径漂移也不零命中。
            for term in tokenizer.short_terms(query):
                pattern = "%" + term + "%"
                for row in conn.execute(
                    "SELECT rowid FROM memories WHERE body LIKE ? OR abstract LIKE ? OR seg LIKE ?",
                    (pattern, pattern, pattern),
                ):
                    relevance.setdefault(row["rowid"], 0.5)

            # 语义分数融合（RRF）：关键词命中得基础分，语义命中叠加。
            semantic = {}
            if self._embedding_on() and relevance:
                semantic = self._semantic_scores(query, list(relevance.keys()), readonly=readonly)

            # 检索回馈：读历史访问计数，用于 boost 上浮（本次命中在排序后才记录）。
            access_counts = self._access_counts(conn)

            results = []
            for rowid, rel in relevance.items():
                row = conn.execute("SELECT * FROM memories WHERE rowid=?", (rowid,)).fetchone()
                if row is None:
                    continue
                if type_filter and row["type"] != type_filter:
                    continue
                valid_from = _as_date(row["valid_from"])
                invalid_at = _as_date(row["invalid_at"])
                if valid_from and valid_from > as_of_date:
                    continue
                if historical:
                    if invalid_at and invalid_at <= as_of_date:
                        continue
                else:
                    if row["archived"] or row["deleted"]:
                        continue
                    # invalid_at 条目不再硬排除，改为后面以 expired_penalty 降权
                # 语义融合：把余弦相似度映射到 [0,1] 后与关键词分加权。
                sem = semantic.get(rowid, 0.0)
                sw = float(self.settings.get("semantic_mix", 0.5))
                fused = (1.0 - sw) * rel + sw * (0.5 + 0.5 * sem)
                # ── 方向①：applicability 维度加权 ──
                # 若查询词与 applicability 四槽（audience/scenario）的任一值匹配，加权上浮。
                app_bonus = 1.0
                app_fields = {
                    "app_audience": float(self.settings.get("app_audience_bonus", 1.15)),
                    "app_scenario": float(self.settings.get("app_scenario_bonus", 1.10)),
                }
                for col, bonus in app_fields.items():
                    val = row[col]
                    if val and val.lower() in query.lower():
                        app_bonus += (bonus - 1.0)
                # 被取代条目（带 superseded_by）降权，但不排除；幅度由配置控制。
                penalty = 1.0
                if row["superseded_by"]:
                    penalty *= float(self.settings.get("supersede_penalty", 0.5))
                # 过期条目（带 invalid_at）降权，不再硬排除；过期条目不叠加 recency 衰减。
                has_expired = bool(row["invalid_at"])
                if has_expired:
                    penalty *= float(self.settings.get("expired_penalty", 0.1))
                # boost 基准 + 访问回馈上调；再与新鲜度联动（boost 高衰减慢）。
                base_boost = float(row["boost"])
                boost = self._boost_effective(base_boost, access_counts.get(row["id"], 0))
                if has_expired:
                    score = fused * boost * penalty * app_bonus
                else:
                    score = fused * boost * self._recency(row["valid_from"], as_of_date, boost=boost) * penalty * app_bonus
                results.append({
                    "id": row["id"], "abstract": row["abstract"], "type": row["type"],
                    "score": round(score, 6), "path": row["path"],
                    "host": row["host"],
                    "semantic": round(float(sem), 6),
                    "fused": round(fused, 6), "boost_val": round(boost, 6),
                    "recency": round(self._recency(row["valid_from"], as_of_date, boost=boost) if not has_expired else 1.0, 6),
                    "penalty": round(penalty, 6),
                    "valid_from": row["valid_from"], "invalid_at": row["invalid_at"],
                })
            results.sort(key=lambda item: (-item["score"], item["id"]))
            top = results[:limit]
            if not skip_access:
                self._record_access(conn, [r["id"] for r in top])
                conn.commit()
            return top
        finally:
            conn.close()

    def _record_access(self, conn, entry_ids):
        """把本次召回命中的条目记入访问表（累计次数 + 最近时间）。"""
        now = datetime.now().astimezone().replace(microsecond=0).isoformat()
        for entry_id in entry_ids:
            conn.execute(
                "INSERT INTO access(id, count, last_at) VALUES (?, 1, ?) "
                "ON CONFLICT(id) DO UPDATE SET count=count+1, last_at=excluded.last_at",
                (entry_id, now),
            )

    def list_all(self):
        """全量列出活跃记忆的元数据（含 host / applicability），供仲裁候选发现用。

        只读路径，零模型零网络。返回按 id 排序的字典列表。
        """
        self.sync()
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT id, name, abstract, type, host, valid_from, invalid_at, "
                "superseded_by, applicability FROM memories "
                "WHERE archived=0 ORDER BY id"
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                try:
                    item["applicability"] = json.loads(row["applicability"] or "{}")
                except ValueError:
                    item["applicability"] = {}
                result.append(item)
            return result
        finally:
            conn.close()

    def access_stats(self, entry_id=None):
        """读访问统计：单条或全量（count 降序）。供 GUI 健康页读。"""
        conn = self._connect()
        try:
            if entry_id:
                row = conn.execute(
                    "SELECT id, count, last_at FROM access WHERE id=?", (entry_id,)
                ).fetchone()
                return dict(row) if row else {"id": entry_id, "count": 0, "last_at": ""}
            rows = conn.execute(
                "SELECT id, count, last_at FROM access ORDER BY count DESC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def trace_write(self, trace_id, source_file, chunk_range=None,
                    llm_model=None, llm_temperature=None,
                    raw_candidate_json=None, approved_by=None,
                    approval_decision=None, stored_memory_id=None):
        """写一条蒸馏溯源记录。"""
        conn = self._connect()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO trace(trace_id, source_file, chunk_range, "
                "llm_model, llm_temperature, raw_candidate_json, approved_by, "
                "approval_decision, stored_memory_id) VALUES (?,?,?,?,?,?,?,?,?)",
                (trace_id, source_file, chunk_range,
                 llm_model, llm_temperature, raw_candidate_json, approved_by,
                 approval_decision, stored_memory_id))
            conn.commit()
        finally:
            conn.close()

    def trace_lookup(self, stored_memory_id):
        """根据记忆 ID 反查蒸馏溯源链。"""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM trace WHERE stored_memory_id=? ORDER BY created_at DESC LIMIT 1",
                (stored_memory_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def trace_top_queries(self, limit=10, days=30):
        """最近 D 天内高频查询词 Top-N（从 access 表提取）。"""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT id, count FROM access WHERE last_at >= date('now', ?) "
                "ORDER BY count DESC LIMIT ?",
                ("-%d days" % days, limit)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def build_memory_md(self, budget=None, query=None, limit=None):
        """生成注入用的目录，超出字节预算即截断。

        有 query 时按相关度召回 Top-N（两段式第一段：只注入相关的）；
        无 query 时按名字全量输出（兼容旧行为）。
        """
        self.sync()
        budget = int(self.settings.get("injection_budget_bytes", 8192)) if budget is None else int(budget)
        if query:
            hits = self.recall(query, limit=limit)
            ordered = [(h["abstract"], h["id"], h.get("host") or "unknown") for h in hits]
        else:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT id, abstract, host FROM memories WHERE archived=0 AND deleted=0 ORDER BY id"
                ).fetchall()
            finally:
                conn.close()
            ordered = [(row["abstract"], row["id"], row["host"] or "unknown") for row in rows]
        lines = []
        used = 0
        for abstract, entry_id, host in ordered:
            line = "- %s [%s|%s]\n" % (abstract, entry_id, host)
            size = len(line.encode("utf-8"))
            if used + size > budget:
                break
            lines.append(line)
            used += size
        self.paths.memory_md.write_text("".join(lines), encoding="utf-8")
        return {"lines": len(lines), "bytes": used, "budget": budget}
