#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tests/test_hlc.py — HLC 确权链算子单测（13 用例）"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hlc import (ALGO, Anchor, HLCChain, HMACSigner, verify_merkle_proof,
                 verify_node_five_step)


def mkchain(n=5, key=b"test-key"):
    c = HLCChain(signer_key=key)
    for i in range(n):
        c.append({"type": "t", "content_hash": "h%d" % i, "i": i},
                 actor={"node_id": "n%d" % i, "scope_used": "truth:write:self"})
    return c


class TestHLCChain(unittest.TestCase):
    def test_append_height_and_prev(self):
        c = mkchain(3)
        self.assertEqual([n["height"] for n in c.nodes], [0, 1, 2])
        self.assertEqual(c.nodes[0]["prev_hash"], "0" * 64)
        self.assertEqual(c.nodes[2]["prev_hash"], c.nodes[1]["this_hash"])

    def test_node_structure_complete(self):
        c = mkchain(1)
        n = c.nodes[0]
        for field in ("node_id", "height", "prev_hash", "timestamp", "actor",
                      "payload", "execution", "this_hash", "signature"):
            self.assertIn(field, n)
        self.assertEqual(n["actor"]["scope_used"], "truth:write:self")

    def test_append_requires_content_hash(self):
        c = HLCChain(signer_key=b"k")
        with self.assertRaises(ValueError):
            c.append({"type": "t"})

    def test_verify_chain_clean(self):
        ok, probs = mkchain(5).verify_chain()
        self.assertTrue(ok)
        self.assertEqual(probs, [])

    def test_tamper_payload_detected_and_located(self):
        c = mkchain(4)
        bad = dict(c.nodes[1])
        bad["payload"] = dict(bad["payload"], content_hash="evil")
        c.nodes[1] = bad
        self.assertEqual(c.tamper_scan(), 1)
        ok, _ = c.verify_chain()
        self.assertFalse(ok)

    def test_tamper_prev_break_detected(self):
        c = mkchain(3)
        c.nodes[2]["prev_hash"] = "f" * 64
        self.assertEqual(c.tamper_scan(), 2)

    def test_timestamp_regression_flagged(self):
        c = HLCChain(signer_key=b"k")
        c.append({"type": "t", "content_hash": "a"}, timestamp="2026-12-02T00:00:00Z")
        c.append({"type": "t", "content_hash": "b"}, timestamp="2026-12-01T00:00:00Z")
        ok, probs = c.verify_chain()
        self.assertFalse(ok)
        self.assertTrue(any("时间戳回退" in p for p in probs))

    def test_export_roundtrip(self):
        c = mkchain(2)
        d = c.export()
        self.assertEqual(len(d["nodes"]), 2)
        self.assertEqual(d["nodes"][1]["this_hash"], c.nodes[1]["this_hash"])


class TestMerkle(unittest.TestCase):
    def test_proof_all_indices(self):
        c = mkchain(6)
        root = c.merkle_root()
        for i in range(6):
            self.assertTrue(verify_merkle_proof(c.nodes[i]["this_hash"], c.merkle_proof(i), root), i)

    def test_wrong_leaf_rejected(self):
        c = mkchain(3)
        self.assertFalse(verify_merkle_proof("f" * 64, c.merkle_proof(0), c.merkle_root()))

    def test_empty_chain_root_none(self):
        self.assertIsNone(HLCChain(signer_key=b"k").merkle_root())

    def test_proof_index_out_of_range(self):
        c = mkchain(2)
        with self.assertRaises(IndexError):
            c.merkle_proof(9)


class TestAnchorAndFiveStep(unittest.TestCase):
    def test_anchor_atomic_write_load_match(self):
        c = mkchain(3)
        a = Anchor.from_chain(c)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ANCHOR.json")
            a.write(p)
            a2 = Anchor.load(p)
            self.assertEqual(a2.data, a.data)
        ok, _ = a.matches_chain(c)
        self.assertTrue(ok)

    def test_anchor_detects_chain_growth(self):
        c = mkchain(2)
        a = Anchor.from_chain(c)
        c.append({"type": "t", "content_hash": "new"}, actor={"node_id": "x", "scope_used": "s"})
        ok, detail = a.matches_chain(c)
        self.assertFalse(ok)

    def test_empty_chain_no_anchor(self):
        with self.assertRaises(ValueError):
            Anchor.from_chain(HLCChain(signer_key=b"k"))

    def test_five_step_clean_and_forged(self):
        c = mkchain(2)
        a = Anchor.from_chain(c)
        ok, res = verify_node_five_step(c.nodes[0], c.merkle_proof(0), a, c)
        self.assertTrue(ok)
        forged = dict(c.nodes[1], signature="0" * 64)
        ok, res = verify_node_five_step(forged, c.merkle_proof(1), a, c)
        self.assertFalse(ok)
        self.assertFalse(res[1]["ok"])  # 验签步失败

    def test_five_step_missing_actor_flagged(self):
        c = HLCChain(signer_key=b"k")
        c.append({"type": "t", "content_hash": "z"})  # 无 actor
        a = Anchor.from_chain(c)
        ok, res = verify_node_five_step(c.nodes[0], c.merkle_proof(0), a, c)
        self.assertFalse(ok)
        self.assertFalse(res[3]["ok"])  # 身份规则校验步失败

    def test_hmac_signer_verify(self):
        s = HMACSigner(b"key")
        sig = s.sign("abc")
        self.assertTrue(s.verify("abc", sig))
        self.assertFalse(s.verify("abd", sig))


if __name__ == "__main__":
    unittest.main()
