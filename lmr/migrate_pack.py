"""迁移包的打包、加密、签发与导出编排。

包是单文件，四段结构（见 design.md D2）：

    LMRPKG/1                 ← 格式标识，明文
    {header}                 ← 明文头：计数、时间、指纹，不含任何记忆文本
    {keyring}                ← 密钥段：根密钥包封的包密钥 + 一次性授权
    base64(Fernet(包密钥, tar.gz))   ← 密文体

明文头的存在是为了让「上传前核对」和 `--inspect` 能在不碰密钥的前提下完成；
代价是包的大小与条目数可见，标题与摘要不可见。
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import tarfile
from datetime import datetime
from pathlib import Path

from . import backup as backup_module
from . import config
from . import crypto
from . import frontmatter
from . import keys
from . import migrate
from .errors import BlockedError, CredentialError, IntegrityError, ValidationError

MAGIC = b"LMRPKG/1"
HEADER_FORMAT = "lmr-package/1"


# ---------------------------------------------------------------------------
# 迁移产物目录：位于数据目录之外，避免包、台账、恢复卡被数据目录的 git 跟踪。
# ---------------------------------------------------------------------------

def migration_dir(paths) -> Path:
    return config.resolve_migration_dir(paths.root)


def packages_dir(paths) -> Path:
    return migration_dir(paths) / "packages"


def ledger_path(paths) -> Path:
    return migration_dir(paths) / "grants.json"


def review_path(paths) -> Path:
    return migration_dir(paths) / migrate.REVIEW_FILE


def new_package_id(now=None) -> str:
    stamp = (now or datetime.now().astimezone()).strftime("%Y%m%dT%H%M%S")
    return "lmrpkg-%s" % stamp


# ---------------------------------------------------------------------------
# 包读写
# ---------------------------------------------------------------------------

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_package(payload: bytes, pkg_key: str, header: dict, grant: dict | None) -> bytes:
    """把明文归档封成包字节流。"""
    header = dict(header)
    header["format"] = HEADER_FORMAT
    header["payload_sha256"] = _sha256(payload)
    header["bytes"] = len(payload)
    keyring = {
        "keyring": crypto.wrap_key(pkg_key, _root_key()),
        "grants": [grant] if grant else [],
    }
    body = base64.b64encode(crypto.encrypt_bytes(payload, pkg_key))
    return b"\n".join([
        MAGIC,
        json.dumps(header, ensure_ascii=False).encode("utf-8"),
        json.dumps(keyring, ensure_ascii=False).encode("utf-8"),
        body,
    ])


def _root_key() -> str:
    """取根密钥；没有就报错——导出不允许静默生成新密钥。

    静默生成会让「我一直在用的那把」与「这次包用的那把」悄悄分叉，
    等到要恢复时才发现手里的钥匙打不开。
    """
    key = crypto.load_key(backup_module.KEY_FILE)
    if not key:
        raise ValidationError(
            "本地无根密钥（%s）。请先执行 backup 生成，或用 key-backup 恢复后再导出"
            % backup_module.KEY_FILE)
    return key


def root_key_fingerprint() -> str:
    """根密钥指纹：可对外展示、可写进恢复卡，不泄露密钥本身。"""
    key = _root_key()
    return hashlib.sha256(key.encode("ascii")).hexdigest()[:12]


def read_package(path) -> dict:
    """读包的三段结构（不解密）。格式不对立即拒绝，不做猜测式兼容。"""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValidationError("迁移包无法读取：%s" % path) from exc
    if not raw.startswith(MAGIC + b"\n"):
        raise ValidationError("不是迁移包，或版本不受支持（缺少 %s 标识）" % MAGIC.decode())
    rest = raw[len(MAGIC) + 1:]
    try:
        header_line, rest = rest.split(b"\n", 1)
        keyring_line, body = rest.split(b"\n", 1)
        header = json.loads(header_line.decode("utf-8"))
        keyring = json.loads(keyring_line.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValidationError("迁移包头部损坏，无法解析") from exc
    if header.get("format") != HEADER_FORMAT:
        raise ValidationError("迁移包头格式不符：%s" % header.get("format"))
    return {"header": header, "keyring": keyring, "body": body}


def inspect(path) -> dict:
    """只读头部：不需要任何凭据。"""
    pkg = read_package(path)
    header = pkg["header"]
    grants = pkg["keyring"].get("grants") or []
    return {
        "package_id": header.get("package_id"),
        "created": header.get("created"),
        "items": header.get("items"),
        "bytes": header.get("bytes"),
        "payload_sha256": header.get("payload_sha256"),
        "profile": header.get("profile"),
        "has_grant": bool(grants),
        "grant_expiry": grants[0].get("expiry") if grants else None,
    }


def open_payload(pkg: dict, root_key: str | None = None, grant_code: str | None = None) -> bytes:
    """解出明文归档，并校验指纹。密钥不对与密文被改都会在这里失败。"""
    keyring = pkg["keyring"]
    if root_key:
        try:
            pkg_key = crypto.unwrap_key(keyring["keyring"], root_key)
        except Exception as exc:
            raise IntegrityError("根密钥不正确，无法解封迁移包") from exc
    elif grant_code:
        grants = keyring.get("grants") or []
        if not grants:
            raise ValidationError("该包未签发一次性钥匙，请改用根密钥导入")
        pkg_key = keys.unseal_grant(grants[0], grant_code)
    else:
        raise ValidationError("请提供一次性钥匙或根密钥")

    try:
        payload = crypto.decrypt_bytes(base64.b64decode(pkg["body"]), pkg_key)
    except Exception as exc:
        raise IntegrityError("迁移包解密失败：密文被改动或密钥不匹配") from exc

    expected = pkg["header"].get("payload_sha256")
    if expected and _sha256(payload) != expected:
        raise IntegrityError("迁移包内容指纹与头部声明不一致")
    return payload


# ---------------------------------------------------------------------------
# 归档：只打白名单路径，绝不整目录打包。
# ---------------------------------------------------------------------------

def build_payload(files: dict) -> bytes:
    """把 {arcname: bytes} 打成 tar.gz。arcname 必须相对、不含 .."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for arcname in sorted(files):
            data = files[arcname]
            if arcname.startswith("/") or ".." in Path(arcname).parts:
                raise ValidationError("归档路径非法：%s" % arcname)
            info = tarfile.TarInfo(arcname)
            info.size = len(data)
            info.mtime = int(datetime.now().timestamp())
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def read_payload(payload: bytes) -> dict:
    """把 tar.gz 读成 {arcname: bytes}，拒绝路径穿越与绝对路径。"""
    files = {}
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as tar:
        for member in tar.getmembers():
            target = Path(member.name)
            if target.is_absolute() or ".." in target.parts:
                continue
            if not member.isfile():
                continue
            handle = tar.extractfile(member)
            if handle is None:
                continue
            files[member.name] = handle.read()
    return files


def collect_files(paths, included_entries, attachments: dict | None = None) -> dict:
    """收集要进包的文件。只收白名单，不扫目录。"""
    files = {}
    for entry in included_entries:
        path = Path(entry["path"])
        files["store/" + path.name] = path.read_bytes()
    for name, data in (attachments or {}).items():
        files["attachments/" + name] = data if isinstance(data, bytes) else data.encode("utf-8")
    for path, arcname in (
        (paths.memory_md, "MEMORY.md"),
        (paths.audit, "audit.log"),
        (paths.config, "config.json"),
    ):
        path = Path(path)
        if path.is_file():
            files[arcname] = path.read_bytes()
    if paths.proposals.is_dir():
        for proposal in sorted(paths.proposals.glob("*.json")):
            files["proposals/" + proposal.name] = proposal.read_bytes()
    return files


# ---------------------------------------------------------------------------
# 导出编排
# ---------------------------------------------------------------------------

def _write_atomic(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return path


def plan_report(paths, rules=None, approved_ids=None, refs=None) -> dict:
    """筛选 + 引用分档的合并报告，dry-run 与正式导出共用。"""
    rules = rules or migrate.load_rules()
    matcher = migrate.Matcher(rules)
    plan = migrate.build_plan(paths, rules, approved_ids=approved_ids)
    included_ids = set(plan["included"])
    entries = [e for e in migrate.read_entries(paths) if e["id"] in included_ids]
    if refs is None:
        index = migrate.index_roots(migrate.default_roots(paths, rules))
        refs = migrate.resolve_refs(entries, paths, rules, index=index)
    items = migrate.build_review_items(refs, matcher=matcher)
    return {
        "plan": plan,
        "refs": refs,
        "refs_counts": migrate.refs_summary(refs),
        "entries": entries,
        "review_items": items,
        "attachments": [i["attachment"] for i in items],
    }


def run_export(paths, profile="work", rules_path=None, dry_run=False, grant_ttl=None,
               out=None, force=False, approved_ids=None, rotate_from=None,
               now=None):
    """生成迁移包；dry_run 只返回报告，不写任何文件。

    返回报告字典。正式导出时额外含 package 路径、一次性钥匙与过期时间。
    """
    rules = migrate.load_rules(rules_path)
    if profile:
        rules["profile"] = profile
    report = plan_report(paths, rules, approved_ids=approved_ids)

    if dry_run:
        report["dry_run"] = True
        return report

    # 复核阻断：抽取件必须被人看过。force 是唯一绕过口。
    pending = migrate.pending_reviews(review_path(paths), report["attachments"])
    migrate.save_review(review_path(paths), report["review_items"])
    if pending and not force:
        raise BlockedError(
            "有 %d 份抽取件尚未复核，未生成迁移包：\n  %s\n复核后重跑，或加 --force 跳过"
            % (len(pending), "\n  ".join(pending)))

    if not crypto.available():
        raise ValidationError("未安装加密库 cryptography，无法生成迁移包")

    include = set(report["plan"]["included"])
    entries = [e for e in migrate.read_entries(paths) if e["id"] in include]

    # 抽取件落到迁移目录，不写数据目录：导出不该改动被导出的东西。
    pkg_id = new_package_id(now)
    staging = migration_dir(paths) / pkg_id / "attachments"
    matcher = migrate.Matcher(rules)
    attachments = {}
    # 整篇带入：干净原文原样进包，内容不做任何删改。
    for ref, record in report["refs"].items():
        if record.get("tier") != "inline" or not record.get("resolved"):
            continue
        source = Path(record["resolved"])
        try:
            attachments[source.name] = source.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
    # 章节抽取：只带知识章节，敏感段落剔除，落一份抽取件。
    for item in report["review_items"]:
        text = Path(item["origin"]).read_text(encoding="utf-8", errors="ignore")
        excerpt = migrate.make_excerpt(text, Path(item["origin"]).name, matcher)
        migrate.write_excerpt(staging, Path(item["origin"]).name, excerpt["text"])
        attachments[item["attachment"]] = excerpt["text"]

    files = collect_files(paths, entries, attachments)
    files["refs.json"] = json.dumps({
        "format": "lmr-refs/1",
        "counts": report["refs_counts"],
        "refs": report["refs"],
    }, ensure_ascii=False).encode("utf-8")
    files["manifest.json"] = json.dumps({
        "format": "lmr-manifest/1",
        "source_root": str(paths.root),
        "package_id": pkg_id,
        "created": (now or datetime.now().astimezone()).replace(microsecond=0).isoformat(),
        "profile": rules.get("profile"),
        "items": len(entries),
        "refs_counts": report["refs_counts"],
    }, ensure_ascii=False).encode("utf-8")
    payload = build_payload(files)

    root_key = _root_key()
    pkg_key = crypto.generate_key()
    grant = None
    code = None
    expiry = None
    if grant_ttl:
        grant, code = keys.make_grant(pkg_key, ttl_hours=grant_ttl, now=now)
        expiry = grant["expiry"]

    header = {
        "package_id": pkg_id,
        "created": (now or datetime.now().astimezone()).replace(microsecond=0).isoformat(),
        "items": len(entries),
        "profile": rules.get("profile"),
        "refs_counts": report["refs_counts"],
    }
    data = build_package(payload, pkg_key, header, grant)

    target = Path(out) if out else (packages_dir(paths) / (pkg_id + ".lmrpkg"))
    _write_atomic(target, data)

    # 引用清单与包放在一起，导入后可查断链。
    migrate.write_refs(migration_dir(paths) / (pkg_id + "-refs.json"), report["refs"])

    ledger = keys.load_ledger(ledger_path(paths))
    if rotate_from:
        keys.revoke_grants(ledger, rotate_from)
    if grant:
        keys.record_issue(ledger, pkg_id, grant)
    keys.save_ledger(ledger_path(paths), ledger)

    report.update({
        "dry_run": False,
        "package": str(target),
        "package_id": pkg_id,
        "bytes": len(data),
        "items": len(entries),
        "attachments": len(attachments),
        "grant": keys.format_short_code(code) if code else None,
        "grant_expiry": expiry,
        "root_fingerprint": root_key_fingerprint(),
        "local_copy": str(target),
    })
    return report


# ---------------------------------------------------------------------------
# 导入：先全部校验、落临时目录，最后才动真实数据目录。
#
# 顺序是刻意的：解密失败、指纹不符、条目数对不上、文件解析不了，任何一种
# 都在「动真实目录」之前失败并退出，已有机器的记忆不会被一次坏包毁掉。
# ---------------------------------------------------------------------------

DEFAULT_NEW_HOST = "work-laptop"


def _path_variants(root: str) -> set:
    return {root, root.replace("\\", "/"), root.replace("/", "\\")}


def _rewrite_text(text: str, source_root: str, new_root) -> str:
    """把旧机器数据目录的绝对路径换成新机器的。"""
    if not source_root:
        return text
    for variant in _path_variants(source_root):
        if variant:
            text = text.replace(variant, str(new_root))
    return text


def _rewrite_memory(raw: str, source_root: str, new_root, new_host: str) -> str:
    """改写单条记忆：路径、来源标识与迁移印记。

    旧来源标识不丢——写进 provenance，保留「这条来自哪台机」的可追溯性。
    """
    meta, body = frontmatter.parse(raw)
    old_host = meta.get("host") or ""
    meta["host"] = new_host
    provenance = list(meta.get("provenance") or [])
    marker = "migrated-from:%s" % (old_host or "unknown")
    if marker not in provenance:
        provenance.append(marker)
    meta["provenance"] = provenance
    body = _rewrite_text(body, source_root, new_root)
    return frontmatter.render(meta, body)


def _stage(files: dict, source_root: str, new_root, new_host: str) -> tuple:
    """在内存里完成全部改写与校验，返回 ({arcname: bytes}, manifest)。"""
    manifest = {}
    if "manifest.json" in files:
        try:
            manifest = json.loads(files["manifest.json"].decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValidationError("包内 manifest 无法解析") from exc
    staged, failed = {}, []
    for name, data in files.items():
        if name == "manifest.json":
            continue
        if name.endswith(".md"):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise IntegrityError("迁移包内文本不是合法 UTF-8：%s" % name) from exc
            if name.startswith("store/"):
                try:
                    staged[name] = _rewrite_memory(
                        text, source_root, new_root, new_host).encode("utf-8")
                except Exception:
                    failed.append(name)
            else:
                staged[name] = _rewrite_text(text, source_root, new_root).encode("utf-8")
        else:
            staged[name] = data
    if failed:
        raise IntegrityError("以下记忆无法解析，导入中止：%s" % ", ".join(sorted(failed)))
    return staged, manifest


def _commit(paths, staged: dict, force: bool) -> dict:
    """把已校验内容写进数据目录。同名条目默认不覆盖，记入跳过清单。"""
    imported, skipped = [], []
    for name, data in sorted(staged.items()):
        if name.startswith("store/"):
            dest = Path(paths.store) / Path(name).name
        elif name.startswith("attachments/"):
            dest = Path(paths.attachments) / Path(name).name
        elif name.startswith("proposals/"):
            dest = Path(paths.proposals) / Path(name).name
        elif name in ("MEMORY.md", "audit.log"):
            dest = Path(paths.root) / name
        else:
            # config.json 等机器相关文件不导入：新机的配置不该被旧机覆盖。
            skipped.append(name)
            continue
        if dest.exists() and not force:
            skipped.append(name)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        imported.append(name)
    return {"imported": imported, "skipped": skipped}


def run_import(paths, package, grant=None, root_key=None, new_host=None,
               no_host=True, rebuild_index=True, dry_run=False, force=False):
    """从迁移包导入。失败时保证既有数据目录不被改动。"""
    pkg = read_package(package)
    header = pkg["header"]
    pkg_id = header.get("package_id") or ""

    if not grant and not root_key:
        raise ValidationError(
            "请提供一次性钥匙或根密钥：\n"
            "  --grant <短码>   临时交接用，过期需回旧机重签\n"
            "  --key <根密钥>   长期自用，不受有效期限制")

    ledger_file = ledger_path(paths)
    ledger = keys.load_ledger(ledger_file)
    if grant:
        if keys.is_locked(ledger, pkg_id):
            raise CredentialError(
                "该包在本机的短码通道已因连续失败被锁定，请改用根密钥导入")
        entry = keys.find_grant(ledger, pkg_id, grant)
        if entry and entry.get("consumed"):
            raise CredentialError("该一次性钥匙已在本机使用过，请回旧机重新签发")
        try:
            payload = open_payload(pkg, grant_code=grant)
        except CredentialError:
            keys.record_failure(ledger, pkg_id)
            keys.save_ledger(ledger_file, ledger)
            raise
        keys.record_success(ledger, pkg_id, grant)
        keys.save_ledger(ledger_file, ledger)
    else:
        payload = open_payload(pkg, root_key=root_key)

    files = read_payload(payload)
    store_files = [n for n in files if n.startswith("store/")]
    declared = header.get("items")
    if isinstance(declared, int) and len(store_files) != declared:
        raise IntegrityError(
            "条目数不一致：包头声明 %d 条，实际 %d 条" % (declared, len(store_files)))

    new_host = new_host or DEFAULT_NEW_HOST
    source_root = manifest_root(files)
    staged, manifest = _stage(files, source_root, paths.root, new_host)

    report = {
        "package_id": pkg_id,
        "source_root": source_root,
        "entries": len(store_files),
        "attachments": len([n for n in staged if n.startswith("attachments/")]),
        "new_host": new_host,
        "dry_run": dry_run,
    }
    if dry_run:
        report["would_import"] = len(staged)
        return report

    refs_blob = staged.pop("refs.json", None)
    result = _commit(paths, staged, force)
    if refs_blob:
        refs_file = migration_dir(paths) / ("%s-refs.json" % (pkg_id or "imported"))
        refs_file.parent.mkdir(parents=True, exist_ok=True)
        refs_file.write_bytes(refs_blob)
    report["imported"] = len([n for n in result["imported"] if n.startswith("store/")])
    report["skipped"] = result["skipped"]

    if rebuild_index:
        report["index"] = _rebuild(paths)
    else:
        report["index"] = "skipped"

    # 宿主接入是可选项：新机宿主未定时不能让它卡住整个导入。
    report["host"] = "skipped" if no_host else _install_host(report)
    return report


def manifest_root(files: dict) -> str:
    """从包内 manifest 取旧机数据目录；缺失时返回空串（不做路径改写）。"""
    raw = files.get("manifest.json")
    if not raw:
        return ""
    try:
        return (json.loads(raw.decode("utf-8")) or {}).get("source_root") or ""
    except (ValueError, UnicodeDecodeError):
        return ""


def _rebuild(paths):
    try:
        from . import config as config_module
        from . import index as index_module
        settings = config_module.settings_for(paths.root)
        index_module.Index(paths, settings).rebuild()
        return "rebuilt"
    except Exception as exc:  # 索引可重建，失败不阻断导入
        return "failed: %s" % exc


def _install_host(report):
    """宿主接入暂未提供适配器：明确报未接入，不假装成功。"""
    return "not-configured"


def broken_refs(paths, package_id=None) -> list:
    """读取导入/导出时留下的引用清单，返回仍为断链的条目。"""
    base = migration_dir(paths)
    if package_id:
        candidates = [base / ("%s-refs.json" % package_id)]
    else:
        candidates = sorted(base.glob("*-refs.json"))
        candidates = candidates[-1:] if candidates else []
    for path in candidates:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        refs = data.get("refs") or {}
        return [
            {"ref": ref, "hits": rec.get("hits", 0), "reason": rec.get("reason", "")}
            for ref, rec in sorted(refs.items()) if rec.get("tier") == "broken"
        ]
    return []


# ---------------------------------------------------------------------------
# 密钥恢复卡：根密钥的唯一可靠冗余手段。
#
# 恢复卡与包必须物理分离——两者放在一起，加密等于没做。它也不进任何仓库：
# 卡片上除了密钥还有包清单，等于把「哪把钥匙开哪个包」一并交出去。
# ---------------------------------------------------------------------------

def recovery_card(paths=None, paper=False):
    """输出恢复卡。paper=True 时给可打印/可手抄的纯文本。"""
    key = _root_key()
    fingerprint = root_key_fingerprint()
    packages = []
    if paths is not None:
        for package in sorted(packages_dir(paths).glob("*.lmrpkg")):
            try:
                info = inspect(package)
            except ValidationError:
                continue
            packages.append({
                "package_id": info.get("package_id"),
                "created": info.get("created"),
                "items": info.get("items"),
                "grant_expiry": info.get("grant_expiry"),
                "file": str(package),
            })

    if not paper:
        return {
            "format": "lmr-recovery/1",
            "fingerprint": fingerprint,
            "key": key,
            "packages": packages,
            "note": "把 key 与 fingerprint 存到与密文不同的物理位置；本卡片不进仓库",
        }

    groups = backup_module._key_groups(key)
    lines = [
        "记忆迁移 · 密钥恢复卡",
        "=" * 40,
        "根密钥指纹：%s" % fingerprint,
        "",
        "根密钥（每 4 字符一组，共 %d 字符）：" % len(key),
        groups,
        "",
    ]
    if packages:
        lines.append("已生成的迁移包：")
        for item in packages:
            lines.append("  %s | %s | %s 条 | 短码有效至 %s" % (
                item["package_id"], item["created"], item["items"],
                item["grant_expiry"] or "未签发"))
    else:
        lines.append("已生成的迁移包：无")
    lines += [
        "",
        "存放要求：与密文分开、至少三处（微信收藏 / 密码管理器 / 纸质或离线介质）。",
        "本卡片不要放进任何仓库，也不要与迁移包存在同一目录。",
        "抄写后用 key-verify 核对：错一位的结果不是报错，而是静默解不开。",
    ]
    return "\n".join(lines) + "\n"
