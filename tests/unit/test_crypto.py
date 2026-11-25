"""加解密原语（lmr.crypto）单元测试。"""

from __future__ import annotations

import unittest

import pytest

from lmr import crypto
from lmr.errors import ValidationError

pytestmark = pytest.mark.unit


def _require_crypto():
    if not crypto.available():
        raise unittest.SkipTest("未安装 cryptography，跳过加密用例")


class EnvelopeTest(unittest.TestCase):
    """三层信封里「包封/解封」这一环。"""

    def setUp(self):
        _require_crypto()
        self.root = crypto.generate_key()
        self.pkg = crypto.generate_key()

    def test_wrap_unwrap_roundtrip(self):
        token = crypto.wrap_key(self.pkg, self.root)
        self.assertEqual(crypto.unwrap_key(token, self.root), self.pkg)

    def test_wrong_outer_key_cannot_unwrap(self):
        token = crypto.wrap_key(self.pkg, self.root)
        other = crypto.generate_key()
        with self.assertRaises(Exception):
            crypto.unwrap_key(token, other)

    def test_tampered_token_cannot_unwrap(self):
        token = crypto.wrap_key(self.pkg, self.root)
        # 改动最后一个字符：Fernet 自带 HMAC，必须拒绝而不是解出乱码。
        tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
        with self.assertRaises(Exception):
            crypto.unwrap_key(tampered, self.root)

    def test_package_key_is_random(self):
        self.assertNotEqual(crypto.generate_key(), crypto.generate_key())

    def test_encrypt_without_crypto_raises(self):
        class _None:
            def __call__(self):
                return None

        with self.assertRaises(ValidationError):
            crypto.encrypt_bytes(b"x", self.pkg, fernet_factory=_None())
