"""迁移层密钥：一次性钥匙（短码）、派生、授权封装与钥匙台账。

三层关系（见 openspec/changes/2026-11-25-memory-migration/design.md D1）：

    根密钥 ──包封──> 包密钥 ──加密──> 迁移包正文
    短码 ──PBKDF2──> 派生密钥 ──包封──> 包密钥

短码本身熵约 60 bit，单独作为保密来源可被离线穷举，因此它只负责解开封装的
包密钥；真正的保密强度来自随机 32 字节的包密钥。短码的高迭代派生只用于把
「每次尝试」的成本抬高到不可行的量级。

有效期是**策略**而非密码学约束：解封时比对系统时间，改时钟或改代码可以绕过。
它的真实作用是防止「把包临时给别人用、之后忘了回收」，不宣称能阻止有心人。
唯一有密码学效果的作废手段是重新生成包密钥（rotate）。
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from . import crypto
from .errors import CredentialError, ValidationError

# Crockford Base32：去掉 I / L / O / U，避免 0-O、1-I-L 看错。
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 12
KDF_ITERATIONS = 600_000
DEFAULT_TTL_HOURS = 72
FAILURE_LIMIT = 5

# 抄写/口述时最常见的三种误读，按 Crockford 约定归一。
_CONFUSE_MAP = str.maketrans({"O": "0", "I": "1", "L": "1"})


def new_short_code(length: int = CODE_LENGTH) -> str:
    """生成一次性钥匙的短码（不含分隔符）。"""
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def format_short_code(code: str) -> str:
    """把短码按 4 位分组，便于手抄与口述核对。"""
    code = normalize_short_code(code)
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def normalize_short_code(text: str) -> str:
    """归一化用户输入：去掉空格与连字符、转大写、纠正易混字符。

    非法字符与长度不符都抛 ValidationError，错误信息不回显原文——
    短码本身就是凭据，不能出现在日志里。
    """
    raw = (text or "").strip()
    cleaned = "".join(raw.split()).replace("-", "").replace("_", "")
    code = cleaned.upper().translate(_CONFUSE_MAP)
    if not code:
        raise ValidationError("请提供一次性钥匙")
    illegal = sorted({ch for ch in code if ch not in ALPHABET})
    if illegal:
        raise ValidationError("一次性钥匙含非法字符：%s" % " ".join(illegal))
    if len(code) != CODE_LENGTH:
        raise ValidationError("一次性钥匙长度应为 %d 位（当前 %d 位）" % (CODE_LENGTH, len(code)))
    return code


def code_fingerprint(code: str) -> str:
    """短码指纹：可写进台账与包内明文段，不泄露短码本身。"""
    return hashlib.sha256(normalize_short_code(code).encode("ascii")).hexdigest()[:12]


def derive_kek(code: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> str:
    """由短码派生一把 Fernet 可用的密钥（urlsafe base64 的 32 字节）。"""
    if not salt:
        raise ValidationError("派生密钥缺少 salt")
    if iterations < 100_000:
        raise ValidationError("派生迭代次数过低，拒绝使用")
    normalized = normalize_short_code(code)
    dk = hashlib.pbkdf2_hmac("sha256", normalized.encode("ascii"), salt, iterations, dklen=32)
    return base64.urlsafe_b64encode(dk).decode("ascii")


def make_grant(pkg_key: str, ttl_hours: int = DEFAULT_TTL_HOURS, now=None, code: str | None = None):
    """签发一次性授权，返回 (可公开的 grant 段, 短码)。

    返回的 grant 段**不含短码**，可以直接写进包内明文段与台账；
    短码只在此刻返回给调用方，由调用方展示给用户。
    """
    if ttl_hours <= 0:
        raise ValidationError("有效期必须为正数")
    code = normalize_short_code(code) if code else new_short_code()
    salt = os.urandom(16)
    kek = derive_kek(code, salt)
    issued = (now or datetime.now().astimezone()).replace(microsecond=0)
    expiry = issued + timedelta(hours=ttl_hours)
    grant = {
        "fingerprint": code_fingerprint(code),
        "salt": base64.b64encode(salt).decode("ascii"),
        "iterations": KDF_ITERATIONS,
        "blob": crypto.wrap_key(pkg_key, kek),
        "issued": issued.isoformat(),
        "expiry": expiry.isoformat(),
    }
    return grant, code


def unseal_grant(grant: dict, code: str, now=None) -> str:
    """用短码解开封装的包密钥。

    过期与错误都抛 CredentialError，但两者信息不同：
    - 过期：提示回旧机重签（不是输错，用户不必反复试）
    - 错误：只报「不正确」，不回显短码
    """
    if not isinstance(grant, dict) or not grant.get("blob"):
        raise ValidationError("包内缺少一次性授权段")
    expiry_text = grant.get("expiry")
    if expiry_text:
        try:
            expiry = datetime.fromisoformat(expiry_text)
        except ValueError as exc:
            raise ValidationError("一次性授权的有效期字段格式非法") from exc
        current = (now or datetime.now().astimezone())
        if current > expiry:
            raise CredentialError(
                "一次性钥匙已于 %s 过期，请回旧机重新签发，或改用根密钥导入" % expiry_text)
    try:
        salt = base64.b64decode(grant.get("salt") or "")
    except (ValueError, TypeError) as exc:
        raise ValidationError("一次性授权的 salt 字段非法") from exc
    iterations = int(grant.get("iterations") or KDF_ITERATIONS)
    kek = derive_kek(code, salt, iterations)
    try:
        return crypto.unwrap_key(grant["blob"], kek)
    except Exception as exc:  # InvalidToken 或密钥格式错误
        raise CredentialError("一次性钥匙不正确，请核对后重试（注意 0/O、1/I/L）") from exc


# ---------------------------------------------------------------------------
# 钥匙台账：记录签发与消耗状态，永不保存短码明文。
# ---------------------------------------------------------------------------

def empty_ledger() -> dict:
    return {"format": "lmr-grants/1", "packages": {}}


def load_ledger(path) -> dict:
    """读取台账；文件不存在返回空台账，损坏则明确报错（不静默重置）。"""
    path = Path(path)
    if not path.is_file():
        return empty_ledger()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError("钥匙台账损坏，请检查 %s" % path) from exc
    if not isinstance(data, dict) or not isinstance(data.get("packages"), dict):
        raise ValidationError("钥匙台账结构不符合要求：%s" % path)
    return data


def save_ledger(path, ledger: dict) -> Path:
    """原子写台账：先写临时文件再替换，避免中途失败留下半个文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def package_state(ledger: dict, pkg_id: str) -> dict:
    """取某包的台账状态（不存在则建一个空状态）。"""
    state = ledger.setdefault("packages", {}).setdefault(
        pkg_id, {"failures": 0, "locked": False, "grants": []})
    state.setdefault("failures", 0)
    state.setdefault("locked", False)
    state.setdefault("grants", [])
    return state


def record_issue(ledger: dict, pkg_id: str, grant: dict) -> dict:
    """登记一次签发。只记指纹与时间，不记短码与 blob。"""
    state = package_state(ledger, pkg_id)
    entry = {
        "fingerprint": grant.get("fingerprint"),
        "issued": grant.get("issued"),
        "expiry": grant.get("expiry"),
        "consumed": False,
    }
    state["grants"] = [g for g in state["grants"] if g.get("fingerprint") != entry["fingerprint"]]
    state["grants"].append(entry)
    return entry


def find_grant(ledger: dict, pkg_id: str, code: str):
    """按短码指纹查台账条目，找不到返回 None。"""
    state = package_state(ledger, pkg_id)
    fp = code_fingerprint(code)
    for entry in state["grants"]:
        if entry.get("fingerprint") == fp:
            return entry
    return None


def is_locked(ledger: dict, pkg_id: str) -> bool:
    return bool(package_state(ledger, pkg_id).get("locked"))


def record_failure(ledger: dict, pkg_id: str, limit: int = FAILURE_LIMIT) -> dict:
    """记一次失败；达到阈值即锁定短码通道，返回当前状态。"""
    state = package_state(ledger, pkg_id)
    state["failures"] = int(state.get("failures", 0)) + 1
    if state["failures"] >= limit:
        state["locked"] = True
    return state


def record_success(ledger: dict, pkg_id: str, code: str) -> dict:
    """记一次成功：标记该短码已消耗、清零失败计数、解除锁定。"""
    state = package_state(ledger, pkg_id)
    fp = code_fingerprint(code)
    matched = False
    for entry in state["grants"]:
        if entry.get("fingerprint") == fp:
            entry["consumed"] = True
            entry["consumed_at"] = datetime.now().astimezone().replace(microsecond=0).isoformat()
            matched = True
    if not matched:
        # 新机上首次用短码导入时台账里没有签发记录：补一条已消耗记录，
        # 否则「同一台机器不能用第二次」这条约束会失效。
        state["grants"].append({
            "fingerprint": fp,
            "consumed": True,
            "consumed_at": datetime.now().astimezone().replace(microsecond=0).isoformat(),
        })
    state["failures"] = 0
    state["locked"] = False
    return state


def revoke_grants(ledger: dict, pkg_id: str) -> dict:
    """把某包已签发的钥匙全部标记作废（rotate 时用）。

    注意这只影响台账记录，改不动已经发出去的包——真正的作废靠重新生成
    包密钥；台账标记是为了让本机不再把旧码当作有效凭据。
    """
    state = package_state(ledger, pkg_id)
    for entry in state["grants"]:
        entry["revoked"] = True
    state["locked"] = False
    state["failures"] = 0
    return state
