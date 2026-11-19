"""记忆编辑基础设施：备份/回退 + 双重过滤淘汰。

备份策略：进入编辑模式时自动 initial snapshot，退出时存档 final version。
每条备份为 `<id>--<timestamp>.bak.json`（完整 frontmatter JSON）。
淘汰策略：双重过滤——每 ID 最多 N 版（默认 10）+ 每版最久存 M 天（默认 30）。
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

DEFAULT_MAX_VERSIONS_PER_ID = 10
DEFAULT_MAX_AGE_DAYS = 30


def snapshot(paths, entry_id, frontmatter):
    """拍一条备份快照，返回文件路径。"""
    _ensure_backup_dir(paths)
    ts = datetime.now().strftime("%Y%m%dT%H%M%S%f")[:18]  # 毫秒级去重
    filename = "%s--%s.bak.json" % (entry_id, ts)
    filepath = paths.backups / filename
    filepath.write_text(json.dumps(frontmatter, ensure_ascii=False, indent=2), encoding="utf-8")
    _prune(paths, entry_id)
    return str(filepath)


def latest(paths, entry_id):
    """返回指定 ID 的最新备份内容，无备份则返回 None。"""
    candidates = sorted(paths.backups.glob("%s--*.bak.json" % entry_id), reverse=True)
    if not candidates:
        return None
    return json.loads(candidates[0].read_text(encoding="utf-8"))


def restore(paths, entry_id):
    """从最新备份恢复 frontmatter，返回 (meta, filepath)。无备份则 raise FileNotFoundError。"""
    candidate = latest(paths, entry_id)
    if candidate is None:
        raise FileNotFoundError("无备份可恢复: %s" % entry_id)
    files = sorted(paths.backups.glob("%s--*.bak.json" % entry_id), reverse=True)
    return candidate, str(files[0])


def list_backups(paths, entry_id):
    """列出某 ID 的所有备份时间戳列表（降序）。"""
    files = sorted(paths.backups.glob("%s--*.bak.json" % entry_id), reverse=True)
    return [{"path": str(f), "timestamp": f.stem.split("--")[-1]} for f in files]


def shred(paths, entry_id):
    """彻底清除某 ID 的全部备份文件。"""
    for f in paths.backups.glob("%s--*.bak.json" % entry_id):
        f.unlink()


def _ensure_backup_dir(paths):
    paths.backups.mkdir(parents=True, exist_ok=True)


def _prune(paths, entry_id):
    """双重过滤淘汰：每 ID ≤ N 版 + ≤ M 天。"""
    max_versions = DEFAULT_MAX_VERSIONS_PER_ID
    max_age = timedelta(days=DEFAULT_MAX_AGE_DAYS)
    now = datetime.now()
    files = sorted(paths.backups.glob("%s--*.bak.json" % entry_id))
    for f in files:
        age = now - datetime.fromtimestamp(f.stat().st_mtime)
        if age > max_age:
            f.unlink()
            continue
    files = sorted(paths.backups.glob("%s--*.bak.json" % entry_id))
    while len(files) > max_versions:
        files[0].unlink()
        files = sorted(paths.backups.glob("%s--*.bak.json" % entry_id))