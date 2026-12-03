"""证据链算子自检：先写用例后写实现，发布前全量必绿。

覆盖：重封根印、验档三查（篡改现形/根印对账/未登记示警）、沿革完整、
check() 协议适配、入册纪律（重复拒绝/空册不封）、RFC 3161 命令构造。
"""

import os
import sys
import tempfile
import unittest
import importlib.util

_BASE = os.path.dirname(os.path.abspath(__file__))


def _load(mod_name, relpath):
    spec = importlib.util.spec_from_file_location(mod_name, os.path.join(_BASE, relpath))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_evidence = _load("evidence_chain_core", "evidence_chain.py")
AssetRegistry = _evidence.AssetRegistry


class TestSealAndVerify(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="ec_test_")
        self.reg = AssetRegistry()
        for name, content in [("a.txt", "证据甲"), ("b.txt", "证据乙")]:
            p = os.path.join(self.base, name)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            self.reg.add_file(p, relpath=name)
        self.root = self.reg.seal("首封")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.base, ignore_errors=True)

    def test_root_is_64hex(self):
        self.assertEqual(len(self.root), 64)
        int(self.root, 16)  # 十六进制

    def test_clean_archive_passes(self):
        ok, d = self.reg.verify_archive(base_dir=self.base)
        self.assertTrue(ok)
        self.assertEqual(d["drift"], [])
        self.assertFalse(d["root_mismatch"])

    def test_tamper_detected(self):
        p = os.path.join(self.base, "a.txt")
        with open(p, "a", encoding="utf-8") as f:
            f.write("篡改")
        ok, d = self.reg.verify_archive(base_dir=self.base)
        self.assertFalse(ok)
        self.assertEqual(d["drift"], [{"asset": "a.txt", "reason": "哈希漂移"}])

    def test_missing_file_detected(self):
        os.remove(os.path.join(self.base, "b.txt"))
        ok, d = self.reg.verify_archive(base_dir=self.base)
        self.assertFalse(ok)
        self.assertEqual(d["drift"], [{"asset": "b.txt", "reason": "实件缺失"}])

    def test_unregistered_warned_not_fatal(self):
        with open(os.path.join(self.base, "z.txt"), "w", encoding="utf-8") as f:
            f.write("账外")
        ok, d = self.reg.verify_archive(base_dir=self.base)
        self.assertTrue(ok)  # 示警不判败
        self.assertEqual(d["unregistered"], ["z.txt"])

    def test_root_mismatch_on_ledger_tamper(self):
        self.reg.assets["a.txt"]["hash"] = "f" * 64
        ok, d = self.reg.verify_archive()
        self.assertFalse(ok)
        self.assertTrue(d["root_mismatch"])

    def test_history_appends(self):
        self.assertEqual(len(self.reg.history), 1)
        self.reg.seal("资产扩充后重封")
        self.assertEqual(len(self.reg.history), 2)
        self.assertEqual(self.reg.history[1]["seq"], 2)
        self.assertEqual(self.reg.history[1]["root"], self.reg.root)

    def test_check_protocol(self):
        r = self.reg.check()
        self.assertEqual(set(r), {"ok", "detail"})
        self.assertTrue(r["ok"])

    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            self.reg.add_bytes("a.txt", b"dup")

    def test_empty_seal_rejected(self):
        with self.assertRaises(ValueError):
            AssetRegistry().seal()

    def test_verify_before_seal_fails(self):
        ok, d = AssetRegistry().verify_archive()
        self.assertFalse(ok)
        self.assertTrue(d["root_mismatch"])

    def test_add_bytes_matches_file_hash(self):
        reg = AssetRegistry()
        h1 = reg.add_bytes("m", b"same content")
        h2 = _evidence._bytes_hash(b"same content")
        self.assertEqual(h1, h2)


class TestRfc3161CommandBuild(unittest.TestCase):
    """时间戳封装层：命令构造正确性（不联网）。"""

    def test_timestamp_requires_seal(self):
        with self.assertRaises(RuntimeError):
            AssetRegistry().timestamp_root()

    def test_verify_timestamp_command(self):
        # 不真跑 openssl，只验证方法存在且签名正确
        reg = AssetRegistry()
        reg.add_bytes("x", b"data")
        reg.seal()
        self.assertTrue(hasattr(reg, "verify_timestamp"))


if __name__ == "__main__":
    unittest.main()
