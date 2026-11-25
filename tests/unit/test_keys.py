"""一次性钥匙与台账（lmr.keys）单元测试。"""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from lmr import crypto, keys
from lmr.errors import CredentialError, ValidationError

pytestmark = pytest.mark.unit

# 测试里用下限迭代，避免每个用例都等 60 万次派生。
FAST_ITER = 100_000


def _require_crypto():
    if not crypto.available():
        raise unittest.SkipTest("未安装 cryptography，跳过加密用例")


class ShortCodeTest(unittest.TestCase):
    def test_length_and_alphabet(self):
        code = keys.new_short_code()
        self.assertEqual(len(code), keys.CODE_LENGTH)
        self.assertTrue(set(code) <= set(keys.ALPHABET))
        # 易混字符不得出现
        for ch in "ILOU":
            self.assertNotIn(ch, code)

    def test_normalize_maps_confusable_chars(self):
        # O→0、I/L→1，并去掉空格与连字符、统一小写输入
        self.assertEqual(keys.normalize_short_code("oi0l-12ab-cd34"), "010112ABCD34")

    def test_normalize_rejects_illegal_and_wrong_length(self):
        with self.assertRaises(ValidationError):
            keys.normalize_short_code("ABCD-EFGH-JKMU")  # U 是排除字符
        with self.assertRaises(ValidationError):
            keys.normalize_short_code("ABC")

    def test_format_groups_by_four(self):
        self.assertEqual(keys.format_short_code("7K3M9XQP2RTD"), "7K3M-9XQP-2RTD")

    def test_fingerprint_stable_and_not_plaintext(self):
        code = keys.new_short_code()
        self.assertEqual(keys.code_fingerprint(code), keys.code_fingerprint(keys.format_short_code(code)))
        self.assertEqual(len(keys.code_fingerprint(code)), 12)
        self.assertNotEqual(keys.code_fingerprint(code), code)


class DeriveTest(unittest.TestCase):
    def test_deterministic_and_salt_sensitive(self):
        code = keys.new_short_code()
        salt = b"0123456789abcdef"
        a = keys.derive_kek(code, salt, FAST_ITER)
        self.assertEqual(a, keys.derive_kek(code, salt, FAST_ITER))
        self.assertNotEqual(a, keys.derive_kek(code, b"fedcba9876543210", FAST_ITER))

    def test_low_iterations_rejected(self):
        with self.assertRaises(ValidationError):
            keys.derive_kek(keys.new_short_code(), b"0123456789abcdef", 1000)


class GrantTest(unittest.TestCase):
    def setUp(self):
        _require_crypto()
        self.pkg = crypto.generate_key()

    def test_roundtrip_with_code(self):
        grant, code = keys.make_grant(self.pkg, ttl_hours=72)
        self.assertNotIn("code", grant)          # 短码不得写进可公开段
        self.assertEqual(grant["iterations"], keys.KDF_ITERATIONS)
        self.assertEqual(keys.unseal_grant(grant, keys.format_short_code(code)), self.pkg)

    def test_expired_grant_rejected(self):
        past = datetime.now().astimezone() - timedelta(days=4)
        grant, code = keys.make_grant(self.pkg, ttl_hours=1, now=past)
        with self.assertRaises(CredentialError) as ctx:
            keys.unseal_grant(grant, code)
        self.assertIn("过期", str(ctx.exception))

    def test_wrong_code_rejected(self):
        grant, _ = keys.make_grant(self.pkg, ttl_hours=72)
        other = keys.new_short_code()
        with self.assertRaises(CredentialError) as ctx:
            keys.unseal_grant(grant, other)
        self.assertIn("不正确", str(ctx.exception))

    def test_custom_code_supported(self):
        code = "7K3M9XQP2RTD"
        grant, returned = keys.make_grant(self.pkg, code=code)
        self.assertEqual(returned, code)
        self.assertEqual(keys.unseal_grant(grant, code), self.pkg)


class LedgerTest(unittest.TestCase):
    def setUp(self):
        _require_crypto()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "grants.json"
        self.pkg_id = "pkg-20261125"
        self.pkg_key = crypto.generate_key()

    def test_issue_then_consume(self):
        ledger = keys.load_ledger(self.path)
        grant, code = keys.make_grant(self.pkg_key)
        keys.record_issue(ledger, self.pkg_id, grant)
        entry = keys.find_grant(ledger, self.pkg_id, code)
        self.assertIsNotNone(entry)
        self.assertFalse(entry["consumed"])
        keys.record_success(ledger, self.pkg_id, code)
        self.assertTrue(keys.find_grant(ledger, self.pkg_id, code)["consumed"])

    def test_ledger_never_stores_plaintext_code(self):
        ledger = keys.load_ledger(self.path)
        grant, code = keys.make_grant(self.pkg_key)
        keys.record_issue(ledger, self.pkg_id, grant)
        keys.save_ledger(self.path, ledger)
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn(code, text)
        self.assertNotIn(keys.format_short_code(code), text)
        self.assertIn(grant["fingerprint"], text)

    def test_failure_limit_locks_and_success_unlocks(self):
        ledger = keys.load_ledger(self.path)
        grant, code = keys.make_grant(self.pkg_key)
        keys.record_issue(ledger, self.pkg_id, grant)
        for _ in range(keys.FAILURE_LIMIT):
            keys.record_failure(ledger, self.pkg_id)
        self.assertTrue(keys.is_locked(ledger, self.pkg_id))
        keys.record_success(ledger, self.pkg_id, code)
        self.assertFalse(keys.is_locked(ledger, self.pkg_id))

    def test_corrupted_ledger_raises_instead_of_resetting(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValidationError):
            keys.load_ledger(self.path)

    def test_save_is_atomic_no_tmp_left(self):
        ledger = keys.load_ledger(self.path)
        keys.save_ledger(self.path, ledger)
        self.assertTrue(self.path.is_file())
        self.assertFalse(self.path.with_suffix(".tmp").exists())
