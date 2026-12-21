"""新机自检：一条命令回答「这套记忆现在能不能用」。

判据只有三条，对应三种「不能用」：

1. **读不了** —— 数据目录/索引坏了，检索会失败或返回空；
2. **写不进** —— 目录不可写，新记忆存不下来；
3. **搬不走** —— 没有根密钥，导出与备份做不出来，一旦换机就锁死。

其余检查（分词降级、配置漂移、git 缺失、断链）只报警不判死：
它们会降低体验或丢失可追溯性，但不影响「今天能不能查记忆」。

输出分三级：ok / warn / fail。有 fail 时进程退出码为 8，便于脚本判断。
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from . import backup as backup_module
from . import config
from . import crypto
from . import frontmatter
from . import tokenizer
from .errors import EXIT_UNHEALTHY

OK, WARN, FAIL = "ok", "warn", "fail"


def _item(cid, level, title, detail, hint=""):
    return {"id": cid, "level": level, "title": title, "detail": detail, "hint": hint}


def _probe_writable(directory: Path) -> str:
    """真写一次再删掉：只查权限位在 Windows 上会骗人。"""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            mode="wb", dir=str(directory), prefix=".lmr-doctor-", delete=False)
        try:
            handle.write(b"ok")
            handle.flush()
            os.fsync(handle.fileno())
        finally:
            handle.close()
        Path(handle.name).unlink()
        return ""
    except OSError as exc:
        return str(exc)


def _count_store(paths) -> tuple:
    """活跃条目与归档条目数；软删除（deleted: true）不算活跃，与索引 live 口径一致。

    文件头解析失败时按活跃计，宁可多报也不静默跳过坏文件。
    """
    active = 0
    if paths.store.is_dir():
        for path in paths.store.glob("*.md"):
            try:
                meta, _ = frontmatter.parse(path.read_text(encoding="utf-8"))
            except Exception:
                active += 1
                continue
            if str(meta.get("deleted", "")).strip().lower() in ("true", "1", "yes"):
                continue
            active += 1
    archived = len(list(paths.archive.glob("*.md"))) if paths.archive.is_dir() else 0
    return active, archived


def _index_stats(paths):
    """直接读 SQLite，不经过 Index 封装——自检不该顺手把索引修好。"""
    if not paths.db.is_file():
        return None, "索引文件不存在"
    try:
        conn = sqlite3.connect(str(paths.db))
        try:
            total = conn.execute("SELECT count(*) FROM memories").fetchone()[0]
            live = conn.execute(
                "SELECT count(*) FROM memories WHERE archived=0 AND deleted=0").fetchone()[0]
            meta = dict(conn.execute("SELECT k, v FROM meta").fetchall())
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return None, "索引无法读取：%s" % exc
    return {"total": total, "live": live,
            "tokenizer": meta.get("tokenizer_version", "未知")}, ""


def _root_key_fingerprint():
    key = crypto.load_key(backup_module.KEY_FILE)
    if not key:
        return ""
    import hashlib
    return hashlib.sha256(key.encode("ascii")).hexdigest()[:12]


def _normalize(path) -> str:
    try:
        return str(Path(path).expanduser().resolve()).replace("\\", "/").lower()
    except OSError:
        return str(path).replace("\\", "/").lower()


def _has_git(root) -> bool:
    return (Path(root) / ".git").is_dir()


def _check_config(paths, settings) -> dict:
    """配置漂移：config.json 里记的路径如果不是当前目录，说明拷过机器/换过 --data-dir。"""
    data_config = {}
    if paths.config.is_file():
        try:
            data_config = json.loads(paths.config.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            return _item("config", WARN, "配置", "config.json 无法解析",
                         "删掉该文件或修好 JSON 后重跑")
    recorded = data_config.get("data_dir") or config.load_user_config().get("data_dir")
    if not recorded:
        return _item("config", OK, "配置", "使用默认设置", "")
    if _normalize(recorded) != _normalize(paths.root):
        return _item(
            "config", WARN, "配置",
            "配置里的数据目录是 %s，实际使用 %s" % (recorded, paths.root),
            "用 --data-dir 指定，或把 config.json 的 data_dir 改成当前路径")
    return _item("config", OK, "配置", "数据目录与配置一致", "")


def _useful_terms(abstract: str) -> list:
    """取两个可验证的词：丢掉纯数字与单字，避免「2026 年」这种什么都命中的试查。"""
    terms = []
    for term in tokenizer.query_terms(abstract):
        if len(term) < 2 or term.isdigit() or term in ("年份", "日期"):
            continue
        terms.append(term)
        if len(terms) == 2:
            break
    return terms


def _check_search(paths, stats) -> dict:
    """冒烟检索：拿一条真实记忆的摘要去查索引，查不回来就等于不能用。

    直接打 FTS 表，不走 Index.recall —— 自检不该加载语义模型、也不该顺手写索引。
    """
    if stats is None:
        return _item("search", WARN, "检索", "索引不可用，跳过试查", "")
    try:
        conn = sqlite3.connect(str(paths.db))
        try:
            rows = conn.execute(
                "SELECT name, abstract FROM memories WHERE archived=0 AND deleted=0 "
                "AND abstract IS NOT NULL AND abstract != '' LIMIT 50").fetchall()
            if not rows:
                return _item("search", WARN, "检索", "没有可用于试查的条目", "")
            tried = []
            for name, abstract in rows[:5]:
                terms = _useful_terms(abstract)
                if not terms:
                    continue
                expression = " OR ".join('"%s"' % term.replace('"', '""') for term in terms)
                hits = conn.execute(
                    "SELECT count(*) FROM fts WHERE fts MATCH ?", (expression,)).fetchone()[0]
                tried.append(" ".join(terms))
                if hits:
                    return _item("search", OK, "检索",
                                 "试查「%s」命中 %d 条" % (" ".join(terms), hits), "")
        finally:
            conn.close()
        return _item("search", WARN, "检索",
                     "试查 %s 均未命中，索引可能未覆盖最新条目" % ("、".join(tried) or "无有效词元"),
                     "运行 python mem.py rebuild")
    except sqlite3.Error as exc:
        return _item("search", FAIL, "检索", "索引查询失败：%s" % exc,
                     "运行 python mem.py rebuild")


def _check_migration(paths) -> dict:
    try:
        from . import migrate_pack
        base = migrate_pack.packages_dir(paths)
        packages = sorted(base.glob("*.lmrpkg"))
        if not packages:
            return _item("migration", OK, "迁移包", "本机没有迁移包（仅自用）", "")
        broken = migrate_pack.broken_refs(paths)
        detail = "%d 个包，最近一个断链 %d 条" % (len(packages), len(broken))
        if broken:
            return _item("migration", WARN, "迁移包", detail,
                         "断链表示原文本机找不到；导入后仍可在包内附件里查")
        return _item("migration", OK, "迁移包", detail, "")
    except Exception as exc:
        return _item("migration", WARN, "迁移包", "无法读取迁移目录：%s" % exc, "")


def run(paths, settings=None) -> dict:
    """返回 {ok, counts, checks, data_dir}。不修改任何数据。"""
    settings = settings or config.settings_for(paths.root)
    checks = []

    if not paths.root.is_dir():
        return {
            "ok": False,
            "counts": {OK: 0, WARN: 0, FAIL: 1},
            "data_dir": str(paths.root),
            "checks": [_item("data-dir", FAIL, "数据目录",
                             "未初始化：%s 不存在" % paths.root,
                             "先导入迁移包，或运行 python mem.py init")],
        }

    problem = _probe_writable(paths.root)
    checks.append(_item(
        "data-dir", FAIL if problem else OK, "数据目录",
        problem or str(paths.root), "检查磁盘权限与剩余空间"))

    active, archived = _count_store(paths)
    if active == 0 and archived == 0:
        checks.append(_item("entries", WARN, "条目", "库里没有任何记忆",
                            "导入迁移包：python mem.py import --from <包> --grant <短码>"))
    else:
        checks.append(_item("entries", OK, "条目",
                            "活跃 %d 条，归档 %d 条" % (active, archived), ""))

    stats, error = _index_stats(paths)
    if stats is None:
        checks.append(_item("index", FAIL, "索引", error, "运行 python mem.py rebuild"))
    else:
        drift = stats["live"] != active
        detail = "索引 %d 条（活跃 %d），分词器 %s" % (
            stats["total"], stats["live"], stats["tokenizer"])
        if drift:
            checks.append(_item("index", WARN, "索引", detail + "，与文件数不一致",
                                "运行 python mem.py rebuild"))
        elif stats["tokenizer"] != tokenizer.tokenizer_version():
            checks.append(_item("index", WARN, "索引", detail + "，与当前分词器版本不同",
                                "运行 python mem.py rebuild"))
        else:
            checks.append(_item("index", OK, "索引", detail, ""))

    checks.append(_check_search(paths, stats))

    if crypto.available():
        checks.append(_item("crypto", OK, "加密库", "cryptography 已安装", ""))
    else:
        checks.append(_item("crypto", WARN, "加密库", "未安装 cryptography",
                            "导出与备份不可用；需要时 pip install cryptography"))

    fingerprint = _root_key_fingerprint()
    if fingerprint:
        checks.append(_item("root-key", OK, "根密钥",
                            "已就位，指纹 %s" % fingerprint, ""))
    else:
        checks.append(_item("root-key", WARN, "根密钥",
                            "本机没有根密钥（%s）" % backup_module.KEY_FILE,
                            "读记忆不受影响；要导出/备份请用 key-backup 恢复"))

    checks.append(_check_config(paths, settings))

    if _has_git(paths.root):
        checks.append(_item("git", OK, "审计", "私有 git 已启用", ""))
    else:
        checks.append(_item("git", WARN, "审计", "数据目录没有 git",
                            "历史变更不可追溯；运行 python mem.py rebuild 不会补，需 init"))

    checks.append(_check_migration(paths))

    try:
        version = sys.version_info
        if version >= (3, 11):
            checks.append(_item("python", OK, "运行环境",
                                "Python %d.%d.%d" % version[:3], ""))
        else:
            checks.append(_item("python", FAIL, "运行环境",
                                "Python %d.%d 低于最低要求 3.11" % version[:2],
                                "升级 Python 后重装依赖"))
    except Exception:
        pass

    counts = {OK: 0, WARN: 0, FAIL: 0}
    for check in checks:
        counts[check["level"]] = counts.get(check["level"], 0) + 1
    return {
        "ok": counts[FAIL] == 0,
        "counts": counts,
        "data_dir": str(paths.root),
        "checks": checks,
    }


MARK = {OK: "[OK]  ", WARN: "[WARN]", FAIL: "[FAIL]"}


def format_report(report) -> str:
    counts = report["counts"]
    lines = [
        "记忆自检 · %s" % report["data_dir"],
        "  通过 %d   提醒 %d   失败 %d" % (counts[OK], counts[WARN], counts[FAIL]),
        "",
    ]
    for check in report["checks"]:
        lines.append("%s %-8s %s" % (MARK[check["level"]], check["title"], check["detail"]))
        if check["hint"] and check["level"] != OK:
            lines.append("            → %s" % check["hint"])
    lines.append("")
    if report["ok"]:
        lines.append("结论：可用。")
    else:
        lines.append("结论：不可用，先处理上面的 [FAIL] 项。")
    return "\n".join(lines) + "\n"


def exit_code(report) -> int:
    return 0 if report["ok"] else EXIT_UNHEALTHY
