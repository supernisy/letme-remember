"""加解密原语：供 backup 与迁移包共用。

这里只放与「备份范围」无关的纯密码学操作——加载加密库、读写密钥、
对字节流做对称加解密。打包哪些文件、清单怎么记，属于调用方（`backup` /
`migrate`）的职责，不在这里。

加密算法沿用 Fernet（AES-128-CBC + HMAC-SHA256），与既有备份格式一致：
一把 32 字节密钥的前 16 字节做 HMAC 签名密钥、后 16 字节做 AES 密钥，
密文自带防篡改——改动任何一个字节都会解密失败，而不是解出乱码。

加密库是可选依赖：未安装时所有入口返回 None 或抛 ValidationError，
由调用方降级为明确的「未配置」提示，绝不产出明文。
"""

from __future__ import annotations

from pathlib import Path

from .errors import ValidationError


def fernet_class():
    """返回 Fernet 类；加密库未安装返回 None（触发优雅降级）。"""
    try:
        from cryptography.fernet import Fernet
        return Fernet
    except ImportError:
        return None


def available() -> bool:
    """加密库是否可用。"""
    return fernet_class() is not None


def generate_key():
    """生成一把新的 Fernet 密钥（44 字符 urlsafe base64 字符串）。

    加密库未安装时返回 None。
    """
    Fernet = fernet_class()
    if Fernet is None:
        return None
    return Fernet.generate_key().decode("ascii")


def load_key(path) -> str | None:
    """从指定路径读取密钥；文件不存在返回 None。"""
    path = Path(path)
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").strip()


def save_key(path, key: str) -> Path:
    """把密钥写入指定路径（父目录自动创建），返回路径。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key + "\n", encoding="utf-8")
    return path


def ensure_key(path):
    """确保指定路径有密钥：没有则生成并落盘。加密库未装返回 None。"""
    existing = load_key(path)
    if existing is not None:
        return existing
    key = generate_key()
    if key is None:
        return None
    save_key(path, key)
    return key


def encrypt_bytes(data: bytes, key: str, fernet_factory=None) -> bytes:
    """用给定密钥加密字节流，返回 Fernet token。

    `fernet_factory` 允许调用方传入自己的工厂（`backup` 用它保留可替换的
    加密实现），未传则用真实 Fernet。
    """
    Fernet = (fernet_factory or fernet_class)()
    if Fernet is None:
        raise ValidationError("未安装加密库 cryptography，无法加密")
    return Fernet(key.encode("ascii")).encrypt(data)


def decrypt_bytes(data: bytes, key: str, fernet_factory=None) -> bytes:
    """用给定密钥解密字节流。密钥错误或密文被改动会抛 InvalidToken。"""
    Fernet = (fernet_factory or fernet_class)()
    if Fernet is None:
        raise ValidationError("未安装加密库 cryptography，无法解密")
    return Fernet(key.encode("ascii")).decrypt(data)


def wrap_key(inner_key: str, outer_key: str) -> str:
    """用外层密钥包封一把内层密钥，返回可明文存放的 token。

    包封的是「密钥」而不是「内容」：这样换外层密钥时只需重写这一小段，
    不必把全部密文重新加密一遍。
    """
    return encrypt_bytes(inner_key.encode("ascii"), outer_key).decode("ascii")


def unwrap_key(token: str, outer_key: str) -> str:
    """用外层密钥解开封装的密钥。外层密钥不对或 token 被改动会抛 InvalidToken。"""
    return decrypt_bytes(token.encode("ascii"), outer_key).decode("ascii")
