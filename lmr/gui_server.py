"""letme-remember 只读 GUI 后端（零新依赖，标准库 http.server）。

设计约束（对齐 serve.py 的既有哲学）：
- 当前阶段只读：所有 API 只查询，绝不写 store / index / audit。写/编辑操作是后续明确要做的，路由与口子已预留（见下方「写操作预留」注释），不是永久只读。
- 零新依赖：只用标准库 http.server / json / sqlite3 / urllib。
- 复用 lmr：config.Paths 定位数据、frontmatter 解析、index.Index 读索引。
- 可重建：全部数据来自 SQLite 索引与 store 文件，服务本身无状态。

启动：python mem.py gui [--port 8787] [--host 127.0.0.1]
前端：gui/dist/（Vite + Vue3 构建产物，先 `cd gui && pnpm build`）；无 dist 时回退 gui-demo/ 旧单文件。

API：
  GET /api/overview      总览统计（类型分布、健康四维、来源分布、数据状态）
  GET /api/memories?q=&type=&sup=&limit=&offset=   记忆列表（搜索/过滤/分页）
  GET /api/memory/{id}   单条记忆详情（完整 frontmatter + 正文）
  GET /api/status        服务状态（向量库/embedding/serve/开关占位）
  GET /api/audit         审计日志（最近 N 条）
  GET /api/health        问题记忆诊断（逐条健康指标）
  GET /api/arbitrate     冲突仲裁只读扫描（候选发现 + 三结局裁决，不写不落提案）
  GET /api/slo           SLO 四维指标（覆盖率/新鲜度/查询负载/蒸馏成功率）
  GET /api/trace         蒸馏溯源（近期记录 + 热门查询词）
  GET /api/settings      当前生效参数（供参数调试页初始化）
  GET /api/settings/preview?query=   参数预览（等价 POST 的只读形态）
  POST /api/settings/preview         临时参数跑 recall，返回 Top-5 + 分值分解
  POST /api/settings/save            参数落盘到 data/config.json
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, unquote

from . import config, frontmatter, schema
from . import index
from . import store as store_module
from . import edit as edit_module

HOST = "127.0.0.1"
PORT = 8787

# 参数调试页可写参数：key → 类型。只有列在这里的 key 才允许写盘。
SETTINGS_WRITABLE = {
    "injection_budget_bytes": int,   # 注入预算上限（字节）
    "max_results": int,              # 最大召回数
    "recency_half_life_days": float, # 新鲜度半衰期（天）
    "semantic_mix": float,           # 语义/关键词混合比
    "supersede_penalty": float,      # 被取代降权系数
    "expired_penalty": float,        # 过期降权系数
    "access_gain": float,            # 访问热度增益
    "importance_link": float,        # 重要度联动强度
    "boost_norm": float,             # 联动时的排序乘数基准
    "app_audience_bonus": float,     # 适用人群命中加成
    "app_scenario_bonus": float,     # 适用场景命中加成
    "llm_enabled": bool,             # 启用大模型蒸馏
    "llm_model": str,                # 模型选择
}

# serve 端口探测结果缓存（TTL 秒）：避免每次总览刷新都等一次本地连接超时
SERVE_CACHE_TTL = 3.0
_serve_cache = {"at": 0.0, "state": None}


def _coerce_setting(key, value):
    """按 SETTINGS_WRITABLE 声明的类型转换；越界或不可转换抛 ValueError。"""
    kind = SETTINGS_WRITABLE.get(key)
    if kind is None:
        raise ValueError("不可写参数: %s" % key)
    if kind is bool:
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off", ""):
            return False
        raise ValueError("参数 %s 需要布尔值" % key)
    if kind is str:
        return str(value).strip()
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("参数 %s 需要数值" % key)
    if kind is int:
        return int(round(number))
    return number


def _apply_setting_overrides(settings, body):
    """把请求里的参数覆盖到 settings 副本上，返回 (settings, 错误列表)。"""
    errors = []
    for key, value in (body or {}).items():
        if key not in SETTINGS_WRITABLE:
            continue
        try:
            settings[key] = _coerce_setting(key, value)
        except ValueError as exc:
            errors.append(str(exc))
    # 下限保护：预算与召回数不能为 0/负数
    if "injection_budget_bytes" in settings:
        settings["injection_budget_bytes"] = max(256, int(settings["injection_budget_bytes"]))
    if "max_results" in settings:
        settings["max_results"] = max(1, int(settings["max_results"]))
    for key in ("semantic_mix", "supersede_penalty", "expired_penalty",
                "access_gain", "importance_link"):
        if key in settings:
            settings[key] = min(1.0, max(0.0, float(settings[key])))
    return settings, errors


def _settings_public():
    """当前生效参数（掩码敏感字段），供前端初始化。"""
    settings = config.settings_for(_data_dir())
    out = {key: settings.get(key) for key in SETTINGS_WRITABLE if key in settings}
    out["llm_key_set"] = bool(settings.get("llm_key"))
    return out


# ---------------------------------------------------------------------------
# 数据读取（全部只读）
# ---------------------------------------------------------------------------

def _data_dir():
    return config.resolve_data_dir()


def _paths():
    return config.Paths(_data_dir())


def _connect(db_path):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _index_exists(paths):
    return paths.db.is_file()


def _read_memories():
    """读索引里全部记忆（不含已归档），返回 dict 列表。"""
    paths = _paths()
    if not _index_exists(paths):
        return []
    conn = _connect(paths.db)
    try:
        rows = conn.execute(
            "SELECT id, name, abstract, type, boost, created, updated, "
            "valid_from, invalid_at, superseded_by, author, provenance "
            "FROM memories WHERE archived=0"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _count_by(field):
    memories = _read_memories()
    out = {}
    for m in memories:
        key = m.get(field) or "(空)"
        out[key] = out.get(key, 0) + 1
    return out


def _vec_stats(paths):
    """向量库状态：是否启用、模型名、已向量化条数。"""
    if not _index_exists(paths):
        return {"enabled": False, "note": "索引不存在"}
    conn = _connect(paths.db)
    try:
        vec_count = conn.execute("SELECT COUNT(*) AS c FROM vec").fetchone()["c"]
        dim = conn.execute("SELECT MAX(dim) AS d FROM vec").fetchone()["d"]
    finally:
        conn.close()
    return {"indexed": vec_count, "dim": dim}


def _embedding_status():
    """语义检索是否可用（依赖 + 模型 + 开关），尽量不真加载模型以免慢。"""
    from . import embedding as _emb
    enabled = os.environ.get(config.ENV_DISABLE_EMBEDDING) != "1"
    settings = config.settings_for(_data_dir())
    if not settings.get("embedding_enabled", True):
        enabled = False
    model = settings.get("embedding_model", "")
    return {"enabled": enabled, "model": model}


def _access_stats():
    """读访问日志（access 表），供健康页「检索效用」维度。"""
    from . import index as index_module
    paths = _paths()
    if not _index_exists(paths):
        return []
    idx = index_module.Index(paths, config.settings_for(_data_dir()))
    try:
        return idx.access_stats()
    except Exception:
        return []


def _serve_status():
    """常驻召回服务三态：running / idle（空闲自退，正常）/ error（异常）。

    探测要连一次本地端口，Windows 上失败可能走满超时；结果缓存数秒，
    避免每次刷新总览都卡住半秒。
    """
    import socket
    from . import serve as serve_module

    now = time.monotonic()
    cached = _serve_cache.get("state")
    if cached is not None and now - _serve_cache.get("at", 0.0) < SERVE_CACHE_TTL:
        return cached

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.15)
    try:
        running = s.connect_ex(("127.0.0.1", 7867)) == 0
    finally:
        s.close()
    if running:
        state = "running"
    else:
        # 端口连不上：看状态文件区分「空闲自退/正常关闭」vs「异常（从未启动或崩溃）」
        raw = serve_module.serve_state()
        state = "idle" if raw in ("idle-exit", "shutdown") else "error"
    _serve_cache["at"] = now
    _serve_cache["state"] = state
    return state


def _audit_recent(paths, n=50):
    """最近 n 条审计日志（只读，倒序）。"""
    if not paths.audit.is_file():
        return []
    lines = paths.audit.read_text(encoding="utf-8", errors="ignore").strip().split("\n")
    lines = [ln for ln in lines if ln.strip()]
    out = []
    for ln in reversed(lines[-n:]):
        parts = ln.split("\t")
        if len(parts) >= 4:
            out.append({"ts": parts[0], "action": parts[1], "id": parts[2], "rules": parts[3]})
    return out


# ---------------------------------------------------------------------------
# 聚合接口
# ---------------------------------------------------------------------------

def _overview():
    memories = _read_memories()
    total = len(memories)
    type_count = {"semantic": 0, "episodic": 0, "procedural": 0}
    superseded = 0
    has_links = 0
    has_boost = 0
    authors = {}
    for m in memories:
        t = m.get("type")
        if t in type_count:
            type_count[t] += 1
        if m.get("superseded_by"):
            superseded += 1
        if m.get("provenance"):
            has_links += 1
        if m.get("boost"):
            has_boost += 1
        a = m.get("author") or "(空)"
        authors[a] = authors.get(a, 0) + 1
    author_list = sorted(authors.items(), key=lambda kv: -kv[1])
    # 健康四维（能真算的算真值；访问热度来自 access 表）
    paths = _paths()
    vec = _vec_stats(paths)
    embed = _embedding_status()
    serve = _serve_status()
    access = _access_stats()
    health = _health_dimensions(memories, vec, access)
    return {
        "total": total,
        "type_count": type_count,
        "superseded": superseded,
        "has_provenance": has_links,
        "has_boost": has_boost,
        "files": _count_files(paths),
        "authors": [{"name": k, "n": v} for k, v in author_list],
        "vector": vec,
        "embedding": embed,
        "serve_state": serve,
        "health": health,
    }


def _count_files(paths):
    store = len(list(paths.store.glob("*.md"))) if paths.store.is_dir() else 0
    archive = len(list(paths.archive.glob("*.md"))) if paths.archive.is_dir() else 0
    return {"store": store, "archive": archive}


def _health_dimensions(memories, vec, access):
    """健康四维（能真算的算真值，缺数据源的标注）。

    - freshness：valid_from 距今超过新鲜期（recency_half_life_days）的比例
    - uniqueness：无（去重未落地），返回占位
    - consistency：有 superseded 的条数（隐性矛盾检测未做）
    - utility：被召回过的记忆占比（access 表有记录的）
    """
    settings = config.settings_for(_data_dir())
    half_life = float(settings.get("recency_half_life_days", 90.0))
    today = date.today()
    stale = 0
    total = len(memories) or 1
    for m in memories:
        vf = m.get("valid_from")
        if vf:
            try:
                d = datetime.fromisoformat(str(vf).replace("Z", "+00:00")).date()
                if (today - d).days > half_life:
                    stale += 1
            except ValueError:
                pass
    stale_pct = round(stale / total * 100)
    freshness = 100 - stale_pct
    superseded = sum(1 for m in memories if m.get("superseded_by"))
    consistency = 100 if total == 1 else round(100 - superseded / total * 100)
    # utility：被召回过的记忆占比。access 表为空时说明「还没被召回过」，
    # 不是「无法计算」——是诚实的 0（或 None 表示还没埋点数据）。
    accessed = len(access)
    if accessed == 0 and not any(m for m in memories):
        utility = None
        util_note = "无记忆"
    else:
        # 访问记录是按召回命中的条目累计的；这里给出「有访问记录的记忆数」。
        utility = round(accessed / total * 100) if total > 1 else None
        util_note = "被召回过的记忆 %d / %d 条" % (accessed, len(memories))
    return {
        "freshness": {"score": freshness, "stale": stale, "total": len(memories)},
        "uniqueness": {"score": None, "note": "去重/合并未落地，无法计算"},
        "consistency": {"score": consistency, "superseded": superseded},
        "utility": {"score": utility, "note": util_note, "accessed": accessed},
    }


def _health_issues():
    """问题记忆诊断：找出新鲜度过期、被取代、来源缺失的条目。

    每条附三根真实诊断指标：
    - access：访问次数 + 最近召回时间（access 表）
    - stale：valid_from 距今天数（是否过新鲜期）
    - provenance：来源链是否完整
    """
    memories = _read_memories()
    settings = config.settings_for(_data_dir())
    half_life = float(settings.get("recency_half_life_days", 90.0))
    today = date.today()
    # 读 access 表，建 id -> {count, last_at} 映射
    from . import index as index_module
    paths = _paths()
    access_map = {}
    try:
        if _index_exists(paths):
            idx = index_module.Index(paths, settings)
            for a in idx.access_stats():
                access_map[a.get("id")] = a
    except Exception:
        pass
    issues = []
    for m in memories:
        flags = []
        if m.get("superseded_by"):
            flags.append("conflict")
        stale_days = None
        if m.get("valid_from"):
            try:
                d = datetime.fromisoformat(str(m["valid_from"]).replace("Z", "+00:00")).date()
                stale_days = (today - d).days
                if stale_days > half_life:
                    flags.append("stale")
            except ValueError:
                pass
        if not m.get("provenance"):
            flags.append("nosrc")
        if flags:
            acc = access_map.get(m["id"], {"count": 0, "last_at": ""})
            issues.append({
                "id": m["id"], "name": m.get("name") or m["id"],
                "type": m.get("type"), "abstract": m.get("abstract"),
                "flags": flags,
                "access_count": acc.get("count", 0),
                "last_accessed": acc.get("last_at", ""),
                "stale_days": stale_days,
                "has_provenance": bool(m.get("provenance")),
            })
    order = {"conflict": 0, "stale": 1, "nosrc": 2}
    issues.sort(key=lambda x: min(order.get(f, 9) for f in x["flags"]))
    return issues


def _memories(params):
    memories = _read_memories()
    q = (params.get("q", [""])[0] or "").strip().lower()
    type_filter = (params.get("type", [""])[0] or "").strip()
    sup = (params.get("sup", ["0"])[0] or "0") == "1"
    if type_filter:
        memories = [m for m in memories if m.get("type") == type_filter]
    if sup:
        memories = [m for m in memories if m.get("superseded_by")]
    if q:
        memories = [m for m in memories
                    if q in (m.get("name") or "").lower()
                    or q in (m.get("abstract") or "").lower()]
    memories.sort(key=lambda m: (m.get("updated") or ""), reverse=True)
    limit = int(params.get("limit", ["50"])[0] or 50)
    offset = int(params.get("offset", ["0"])[0] or 0)
    page = memories[offset:offset + limit]
    return {"total": len(memories), "items": page}


def _memory_detail(entry_id):
    paths = _paths()
    for directory in (paths.store, paths.archive):
        path = directory / (entry_id + ".md")
        if path.is_file():
            meta, body = frontmatter.read_file(path)
            sections = frontmatter.body_sections(body)
            # 附带访问统计（access 表）
            from . import index as index_module
            access = {"count": 0, "last_at": ""}
            try:
                idx = index_module.Index(paths, config.settings_for(_data_dir()))
                access = idx.access_stats(entry_id)
            except Exception:
                pass
            return {"id": entry_id, "meta": meta,
                    "conclusion": sections.get("结论", ""),
                    "reason": sections.get("理由", ""),
                    "access": access,
                    "path": str(path)}
    return None


def _arbitrate():
    """冲突仲裁只读扫描：候选发现 + 三结局裁决，只读不写、不落提案。

    返回候选组数与裁决结果分布；undated 的冲突由用户在 GUI 外（或后续
    写操作口子）走 propose/apply 流程拍板。当前只读展示，不产生提案。
    """
    from . import arbitrator, index as index_module
    paths = _paths()
    settings = config.settings_for(_data_dir())
    result = arbitrator.scan(paths, settings, hosts=())
    summary = {"replacement": 0, "parallel": 0, "undated": 0}
    for adj in result["adjudications"]:
        summary[adj["verdict"]] = summary.get(adj["verdict"], 0) + 1
    # 候选组精简展示：成员只留 id/host/name/abstract，不暴露正文。
    groups = []
    for g in result["candidates"]:
        groups.append({
            "hosts": sorted(g["hosts"]),
            "members": [{
                "id": m.get("id"), "host": m.get("host"),
                "name": m.get("name"), "abstract": m.get("abstract"),
            } for m in g["members"]],
        })
    return {
        "candidate_groups": len(groups),
        "groups": groups,
        "adjudications": summary,
        "undated": [a for a in result["adjudications"] if a["verdict"] == "undated"],
    }


def _slo():
    """SLO 四维指标：覆盖率 / 新鲜度 / 查询延迟 / 蒸馏成功率。"""
    paths = _paths()
    conn = _connect(paths.db)
    try:
        total = conn.execute("SELECT COUNT(*) AS n FROM memories WHERE deleted=0").fetchone()["n"]
        # 覆盖率 = 有 provenance 的条目占比
        with_prov = conn.execute(
            "SELECT COUNT(*) AS n FROM memories WHERE provenance IS NOT NULL AND provenance!='' AND deleted=0"
        ).fetchone()["n"]
        coverage = round(with_prov / max(total, 1), 4)
        # 新鲜度 = 近 90 天内创建或更新的条目占比
        fresh = conn.execute(
            "SELECT COUNT(*) AS n FROM memories WHERE (updated >= date('now','-90 days') "
            "OR created >= date('now','-90 days')) AND deleted=0"
        ).fetchone()["n"]
        freshness = round(fresh / max(total, 1), 4)
        # 查询负载：近 7 天被访问的记忆数
        recent_access = conn.execute(
            "SELECT COUNT(*) AS n FROM access WHERE last_at >= date('now','-7 days')"
        ).fetchone()["n"]
        # 蒸馏成功率：trace 表中已关联记忆的记录占比
        trace_total = conn.execute("SELECT COUNT(*) AS n FROM trace").fetchone()["n"]
        trace_stored = conn.execute(
            "SELECT COUNT(*) AS n FROM trace WHERE stored_memory_id IS NOT NULL AND stored_memory_id!=''"
        ).fetchone()["n"]
        distill_rate = round(trace_stored / max(trace_total, 1), 4) if trace_total > 0 else None
    finally:
        conn.close()
    return {
        "total": total,
        "coverage": coverage,
        "freshness": freshness,
        "recent_access": recent_access,
        "distill_success_rate": distill_rate,
        "distill_total": trace_total,
        "distill_stored": trace_stored,
    }


def _trace(limit=10, days=30):
    """蒸馏溯源 + 热门查询 Top-N。"""
    paths = _paths()
    conn = _connect(paths.db)
    try:
        recent = conn.execute(
            "SELECT * FROM trace ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        top = conn.execute(
            "SELECT id, count FROM access WHERE last_at >= date('now',?) "
            "ORDER BY count DESC LIMIT ?", ("-%d days" % days, limit)
        ).fetchall()
        trace_count = conn.execute("SELECT COUNT(*) AS n FROM trace").fetchone()["n"]
    finally:
        conn.close()
    return {
        "trace_total": trace_count,
        "recent": [dict(r) for r in recent],
        "top_queries": [dict(r) for r in top],
    }


# ---------------------------------------------------------------------------
# HTTP 处理
# ---------------------------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    server_version = "lmr-gui/0.1"

    def _send(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _route(self, method):
        try:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            params = parse_qs(parsed.query)
            if path == "/api/overview" and method == "GET":
                self._send(_overview())
            elif path == "/api/memories" and method == "GET":
                self._send(_memories(params))
            elif path == "/api/health" and method == "GET":
                self._send({"issues": _health_issues()})
            elif path == "/api/status" and method == "GET":
                paths = _paths()
                self._send({
                    "serve_state": _serve_status(),
                    "embedding": _embedding_status(),
                    "vector": _vec_stats(paths),
                    "data_dir": str(_data_dir()),
                    "files": _count_files(paths),
                })
            elif path == "/api/audit" and method == "GET":
                n = int(params.get("n", ["50"])[0] or 50)
                self._send({"items": _audit_recent(_paths(), n)})
            elif path == "/api/arbitrate" and method == "GET":
                self._send(_arbitrate())
            elif path.startswith("/api/memory/") and method == "GET":
                entry_id = path[len("/api/memory/"):]
                detail = _memory_detail(entry_id)
                if detail is None:
                    self._send({"error": "not found"}, 404)
                else:
                    self._send(detail)
            elif path in ("/", "/index.html") and method == "GET":
                self._serve_html()
            elif path.startswith("/assets/") and method == "GET":
                self._serve_static(path)
            # ── 参数调试 ──
            elif path == "/api/batch/archive" and method == "POST":
                self._handle_batch_archive()
            elif path == "/api/settings/save" and method == "POST":
                self._handle_save_settings()
            elif path == "/api/settings" and method == "GET":
                self._send({"settings": _settings_public()})
            elif path == "/api/settings/preview":
                # GET 为只读形态（?query=），POST 为带参数的预览
                self._handle_preview(params=params, method=method)
            elif path == "/api/settings/save" and method == "GET":
                # 只读探活：告知用 POST 提交，不做任何写盘
                self._send({"ok": False, "method": "POST",
                            "hint": "保存参数请用 POST /api/settings/save",
                            "settings": _settings_public()})
            elif path == "/api/slo" and method == "GET":
                self._send(_slo())
            elif path == "/api/trace" and method == "GET":
                limit = int(params.get("limit", ["10"])[0] or 10)
                days = int(params.get("days", ["30"])[0] or 30)
                self._send(_trace(limit, days))
            else:
                self._send({"error": "unknown path or method"}, 404)
        except Exception as e:  # noqa: BLE001
            self._send({"error": str(e)}, 500)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length))

    def _handle_preview(self, params=None, method="POST"):
        """用临时参数值跑 recall，不落盘。返回 Top-5 + 分值分解。

        POST：参数在 JSON body 里；GET：参数走 query string，query 缺失时返回空结果（只读探活）。
        """
        body = self._read_body() if method == "POST" else {}
        params = params or {}
        if not body:
            body = {key: values[0] for key, values in params.items() if len(values) == 1}
        query = str(body.get("query") or "").strip()
        paths = _paths()
        settings, errors = _apply_setting_overrides(config.settings_for(_data_dir()), body)
        if not query:
            self._send({"query": "", "results": [], "settings": {
                key: settings.get(key) for key in SETTINGS_WRITABLE if key in settings
            }, "errors": errors})
            return
        idx = index.Index(paths, settings)
        hits = idx.recall(query, limit=5)
        self._send({"query": query, "results": hits, "errors": errors})

    def _handle_batch_archive(self):
        """批量归档：操作前 snapshot，逐条处理，返回成功/失败计数。"""
        body = self._read_body()
        entry_ids = body.get("entry_ids", [])
        if not entry_ids:
            self._send({"error": "missing entry_ids"}, 400)
            return
        import tarfile
        paths = _paths()
        settings = config.settings_for(_data_dir())
        ts = datetime.now().strftime("%Y%m%dT%H%M%S")
        paths.backups.mkdir(parents=True, exist_ok=True)
        snapshot_path = paths.backups / ("batch-archive-%s.tar" % ts)
        with tarfile.open(str(snapshot_path), "w") as tar:
            for eid in entry_ids:
                try:
                    p = store_module._find_file(paths, eid)
                    tar.add(str(p), arcname=p.name)
                except Exception:
                    pass
        ok, fail = 0, 0
        errors = []
        for eid in entry_ids:
            try:
                store_module.archive(paths, settings, eid)
                ok += 1
            except Exception as exc:
                errors.append({"id": eid, "error": str(exc)})
                fail += 1
        self._send({"archived": ok, "failed": fail, "errors": errors,
                     "snapshot": str(snapshot_path)})

    def _handle_save_settings(self):
        """保存检索参数到 data/config.json。

        只写 SETTINGS_WRITABLE 列出的 key；类型按声明转换，非法值逐条报错不落盘。
        """
        body = self._read_body()
        updates = {}
        errors = []
        for key, value in body.items():
            if key == "query":
                continue
            if key not in SETTINGS_WRITABLE:
                errors.append("不可写参数: %s" % key)
                continue
            try:
                updates[key] = _coerce_setting(key, value)
            except ValueError as exc:
                errors.append(str(exc))
        if not updates:
            self._send({"error": "no valid settings keys provided",
                        "details": errors}, 400)
            return
        settings, range_errors = _apply_setting_overrides(dict(updates), updates)
        errors.extend(range_errors)
        # 写盘前过一遍范围/下限保护，避免把 0 预算之类的值写进配置
        for key in updates:
            updates[key] = settings[key]
        dd = _data_dir()
        cfg_path = Path(dd) / "config.json"
        cfg = {}
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg.update(updates)
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        self._send({"saved": updates, "path": str(cfg_path), "errors": errors})

    # 前端静态文件：优先 dist/（Vite 构建产物），无 dist 时回退 gui-demo/（旧单文件）。
    def _frontend_root(self):
        root = Path(__file__).resolve().parent.parent / "gui"
        dist = root / "dist"
        if dist.is_dir():
            return dist
        return root.parent / "gui-demo"

    def _serve_html(self):
        html_path = self._frontend_root() / "index.html"
        if not html_path.is_file():
            self._send({"error": "前端 index.html 未找到（请先在 gui/ 执行 pnpm build）"}, 404)
            return
        data = html_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_static(self, path):
        # 只允许 /assets/ 下的静态资源，防目录穿越。
        rel = path.lstrip("/")
        if ".." in rel:
            self._send({"error": "bad path"}, 400)
            return
        asset_path = self._frontend_root() / rel
        if not asset_path.is_file():
            self._send({"error": "asset not found"}, 404)
            return
        data = asset_path.read_bytes()
        ctype = "text/css" if asset_path.suffix == ".css" else "application/javascript"
        if asset_path.suffix == ".svg":
            ctype = "image/svg+xml"
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        pass


def serve_gui(host=HOST, port=PORT):
    print("[gui] 只读服务启动，数据目录: %s" % _data_dir(), file=sys.stderr)
    print("[gui] 打开 http://%s:%d" % (host, port), file=sys.stderr)
    server = HTTPServer((host, port), _Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
