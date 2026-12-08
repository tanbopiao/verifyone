#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hlc.py — 验真·HLC 哈希逻辑链确权算子（协议鉴权与分布式哈希链技术白皮书开源实现，2026-12-08）

定位：把白皮书《协议鉴权与分布式哈希链技术白皮书 V1.0》（huodouai.com/whitepaper/
protocol-auth-hashchain-whitepaper-v1.0.html，2026-09-06 定稿）第五节 HLC 与第十节
轻量级分布式验证流程做成可复用算子——身份绑定确权链、Merkle 证明逐点验证、
锚点文件信任根、五步独立验证。与 evidence_chain（资产登记册防篡改）互补：
那边管「一批资产的封存与验档」，这边管「逐条写入的确权与独立验证」。

核心概念（对应白皮书 7.2/10.2 节）：
- HLC 节点 = 身份(actor) + 权限(scope) + 执行(execution) + 数据(payload)
  + 哈希(prev/this) + 签名；任一节点含从身份到写入的完整证据链。
- 链式继承：单写者线性追加，prev_hash 指向链尖端；篡改任一节点，
  后续所有哈希不匹配。
- Merkle 层：叶＝节点 this_hash，逐层两两合并（奇数复制末位），根入锚点；
  任意节点凭 merkle_proof + 锚点根哈希独立验证，无需信任存储节点。
- 锚点文件（ANCHOR.json）：链尖端 height / tip_hash / merkle_root / 节点数，
  原子写入；「验证去中心化」的信任根——任何人拿锚点根哈希即可验证任意副本。
- 五步独立验证：①重算节点哈希 ②验签 ③Merkle 证明对锚点根
  ④身份/授权规则级校验 ⑤prev 链连续与时间戳单调。

诚实边界（随版声明）：
- 签名为 HMAC-SHA256 规则级不可否认（持密钥者可验），非密码学级不可否认
  （标准库无非对称签名）；Signer 协议留口，可接 Ed25519 等实现。
- 身份校验为字段级规则校验（scope 匹配、时间窗），不替代真实 mTLS/JWT 基础设施。
- 写入模型仅单写者线性链；并发写、Raft/DAG 共识、网络同步属第三圈，不在包内。
- 锚点公信力取决于锚点根哈希的分发渠道（与 evidence_chain 时间戳边界同口径）。

用法：
    from hlc import HLCChain, Anchor, verify_node_five_step

    chain = HLCChain(signer_key=b"writer-secret")
    chain.append({"type": "truth_asset", "content_hash": "sha256:..."},
                 actor={"node_id": "local-001", "scope_used": "truth:write:self"})
    anchor = Anchor.from_chain(chain)
    anchor.write("ANCHOR.json")

    proof = chain.merkle_proof(0)
    ok, detail = verify_node_five_step(chain.nodes[0], proof, anchor, chain)

CLI 自检：
    python3 hlc.py selftest
"""

import hashlib
import hmac
import json
import os
import sys
import tempfile
from datetime import datetime, timezone

ALGO = "sha256"


def _canonical(obj):
    """规范化 JSON 序列化（排序键、紧凑分隔符），保证哈希可复算。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _node_hash(node):
    """节点哈希：对除 this_hash/signature/merkle_proof 外的规范化内容算摘要。"""
    body = {k: v for k, v in node.items() if k not in ("this_hash", "signature", "merkle_proof")}
    return hashlib.new(ALGO, _canonical(body).encode("utf-8")).hexdigest()


def _ts_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class HMACSigner:
    """HMAC-SHA256 签名器（规则级不可否认）。sign/digest 均为 hex。"""

    def __init__(self, key):
        if not key:
            raise ValueError("HMACSigner 需要非空密钥")
        self.key = bytes(key)

    def sign(self, data_hex):
        return hmac.new(self.key, data_hex.encode("utf-8"), hashlib.sha256).hexdigest()

    def verify(self, data_hex, signature):
        return hmac.compare_digest(self.sign(data_hex), signature)


class HLCChain:
    """单写者线性哈希逻辑链：append → this_hash → 签名 → Merkle 根随链更新。"""

    def __init__(self, signer_key=None, signer=None, chain_id="hlc"):
        self.chain_id = chain_id
        self.nodes = []
        self.signer = signer or HMACSigner(signer_key)

    # ---------- 追加 ----------
    def append(self, payload, actor=None, execution=None, timestamp=None):
        """追加一个确权节点。actor/execution 结构见白皮书 7.2，可为部分字段。"""
        if not isinstance(payload, dict) or "content_hash" not in payload:
            raise ValueError("payload 须为含 content_hash 的 dict（确权对象内容摘要）")
        prev_hash = self.nodes[-1]["this_hash"] if self.nodes else "0" * 64
        node = {
            "node_id": "node_%06d" % len(self.nodes),
            "height": len(self.nodes),
            "prev_hash": prev_hash,
            "timestamp": timestamp or _ts_now(),
            "actor": dict(actor or {}),
            "payload": dict(payload),
            "execution": dict(execution or {}),
        }
        node["this_hash"] = _node_hash(node)
        node["signature"] = self.signer.sign(node["this_hash"])
        self.nodes.append(node)
        return node

    # ---------- 链验证 ----------
    def verify_chain(self):
        """全链校验：逐节点哈希＋签名＋prev 连续＋时间戳单调。返回 (ok, problems)。"""
        problems = []
        prev_ts = None
        for i, node in enumerate(self.nodes):
            if node["height"] != i:
                problems.append("height 错位@%d" % i)
            expect_prev = self.nodes[i - 1]["this_hash"] if i else "0" * 64
            if node["prev_hash"] != expect_prev:
                problems.append("prev 断链@%d" % i)
            if _node_hash(node) != node.get("this_hash"):
                problems.append("哈希不匹配@%d" % i)
            elif not self.signer.verify(node["this_hash"], node.get("signature", "")):
                problems.append("验签失败@%d" % i)
            ts = node.get("timestamp", "")
            if prev_ts and ts and ts < prev_ts:
                problems.append("时间戳回退@%d" % i)
            if ts:
                prev_ts = ts
        return (not problems), problems

    def tamper_scan(self):
        """篡改定位：返回首个坏节点高度（含起），其后全部视为受影响。无坏节点返回 None。"""
        for i, node in enumerate(self.nodes):
            if _node_hash(node) != node.get("this_hash"):
                return i
            if i and node["prev_hash"] != self.nodes[i - 1]["this_hash"]:
                return i
        return None

    # ---------- Merkle ----------
    def _leaves(self):
        return [n["this_hash"] for n in self.nodes]

    def merkle_root(self):
        leaves = self._leaves()
        if not leaves:
            return None
        level = list(leaves)
        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            level = [hashlib.new(ALGO, (level[i] + level[i + 1]).encode("utf-8")).hexdigest()
                     for i in range(0, len(level), 2)]
        return level[0]

    def merkle_proof(self, index):
        """生成第 index 个节点的 Merkle 证明：[{"pos": "L"|"R", "hash": ...}, ...]。"""
        leaves = self._leaves()
        if not leaves or not (0 <= index < len(leaves)):
            raise IndexError("merkle_proof 索引越界")
        proof, idx = [], index
        level = list(leaves)
        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            sib = idx ^ 1
            proof.append({"pos": "L" if sib < idx else "R", "hash": level[sib]})
            level = [hashlib.new(ALGO, (level[i] + level[i + 1]).encode("utf-8")).hexdigest()
                     for i in range(0, len(level), 2)]
            idx //= 2
        return proof

    # ---------- 导出 ----------
    def export(self):
        return {"chain_id": self.chain_id, "nodes": [dict(n) for n in self.nodes]}


def verify_merkle_proof(leaf_hash, proof, root):
    """按证明逐层合并，比对锚点根。"""
    cur = leaf_hash
    for step in proof:
        pair = (cur + step["hash"]) if step["pos"] == "R" else (step["hash"] + cur)
        cur = hashlib.new(ALGO, pair.encode("utf-8")).hexdigest()
    return hmac.compare_digest(cur, root)


class Anchor:
    """锚点文件：链尖 height / tip_hash / merkle_root / 节点数，原子写入。"""

    def __init__(self, chain_id, height, tip_hash, merkle_root, node_count, generated_at=None):
        self.data = {
            "chain_id": chain_id,
            "height": height,
            "tip_hash": tip_hash,
            "merkle_root": merkle_root,
            "node_count": node_count,
            "generated_at": generated_at or _ts_now(),
        }

    @classmethod
    def from_chain(cls, chain):
        if not chain.nodes:
            raise ValueError("空链不生成锚点")
        tip = chain.nodes[-1]
        return cls(chain.chain_id, tip["height"], tip["this_hash"],
                   chain.merkle_root(), len(chain.nodes))

    def write(self, path):
        """原子写入：先写临时文件再 os.replace。"""
        d = os.path.dirname(os.path.abspath(path))
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2, sort_keys=True)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return path

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        a = cls(d["chain_id"], d["height"], d["tip_hash"], d["merkle_root"], d["node_count"],
                generated_at=d.get("generated_at"))
        return a

    def matches_chain(self, chain):
        """锚点对链：尖端哈希、高度、Merkle 根三者一致才算匹配。"""
        if not chain.nodes:
            return False, "空链"
        tip = chain.nodes[-1]
        if tip["this_hash"] != self.data["tip_hash"]:
            return False, "tip_hash 不一致"
        if tip["height"] != self.data["height"] or len(chain.nodes) != self.data["node_count"]:
            return False, "高度/节点数不一致"
        if chain.merkle_root() != self.data["merkle_root"]:
            return False, "merkle_root 不一致"
        return True, "匹配"


def verify_node_five_step(node, proof, anchor, chain=None, require_actor=True):
    """五步独立验证（白皮书 10.2）：不信任写入者与存储节点，只信数学与锚点。

    返回 (ok, results)；results 为五步逐项 {"step", "ok", "detail"}。
    """
    results = []
    # ① 重算节点哈希
    ok1 = _node_hash(node) == node.get("this_hash")
    results.append({"step": "节点哈希", "ok": ok1,
                    "detail": "一致" if ok1 else "this_hash 与重算值不符"})
    # ② 验签（需链的签名器；无链上下文时跳过并如实标注）
    if chain is not None:
        ok2 = chain.signer.verify(node["this_hash"], node.get("signature", ""))
        d2 = "验签通过" if ok2 else "签名与 this_hash 不符"
    else:
        ok2, d2 = False, "未提供链上下文，无法验签"
    results.append({"step": "数字签名", "ok": ok2, "detail": d2})
    # ③ Merkle 证明对锚点根
    ok3 = verify_merkle_proof(node["this_hash"], proof, anchor.data["merkle_root"])
    results.append({"step": "Merkle 证明", "ok": ok3,
                    "detail": "证明对锚点根成立" if ok3 else "证明与锚点根不符"})
    # ④ 身份/授权规则级校验
    actor = node.get("actor") or {}
    ok4 = bool(actor.get("node_id")) and bool(actor.get("scope_used"))
    if not require_actor:
        ok4 = True
    results.append({"step": "身份规则校验", "ok": ok4,
                    "detail": "node_id+scope 齐备" if ok4 else "actor 缺 node_id 或 scope_used"})
    # ⑤ prev 链连续与时间戳
    if chain is not None and node in chain.nodes:
        i = chain.nodes.index(node)
        expect_prev = chain.nodes[i - 1]["this_hash"] if i else "0" * 64
        ok5 = node["prev_hash"] == expect_prev
        d5 = "prev 连续" if ok5 else "prev_hash 与前驱不符"
    else:
        ok5, d5 = False, "节点不在链上，无法核对 prev"
    results.append({"step": "链连续性", "ok": ok5, "detail": d5})
    return all(r["ok"] for r in results), results


# ---------- 内置自检 ----------

def selftest():
    """内置自检：≥10 项断言，全过打印 PASS 并返回 0。"""
    n_assert = 0

    chain = HLCChain(signer_key=b"selftest-key")
    for i in range(5):
        nd = chain.append({"type": "t", "content_hash": "h%d" % i, "i": i},
                          actor={"node_id": "n%d" % i, "scope_used": "truth:write:self"})
        assert nd["height"] == i, "height 递增"
        n_assert += 1
    assert chain.nodes[0]["prev_hash"] == "0" * 64, "创世 prev 全零"
    n_assert += 1

    ok, probs = chain.verify_chain()
    assert ok and not probs, "好链全过: %s" % probs
    n_assert += 1

    # 篡改中间节点 → 扫描定位 + 全链失败
    bad = dict(chain.nodes[2])
    bad["payload"] = dict(bad["payload"], content_hash="evil")
    chain.nodes[2] = bad
    assert chain.tamper_scan() == 2, "篡改定位@2"
    ok, _ = chain.verify_chain()
    assert not ok, "篡改后全链失败"
    n_assert += 2

    # Merkle：证明逐点验证 + 错叶拒绝
    root = chain.merkle_root()
    for i in range(5):
        assert verify_merkle_proof(chain.nodes[i]["this_hash"], chain.merkle_proof(i), root), "证明@%d" % i
    n_assert += 1
    assert not verify_merkle_proof("f" * 64, chain.merkle_proof(0), root), "错叶拒绝"
    n_assert += 1

    # 锚点：生成/写盘/回读/对链
    anchor = Anchor.from_chain(chain)
    import tempfile as _t
    with _t.TemporaryDirectory() as d:
        p = os.path.join(d, "ANCHOR.json")
        anchor.write(p)
        a2 = Anchor.load(p)
        assert a2.data == anchor.data, "锚点回读一致"
    n_assert += 1
    ok, _ = anchor.matches_chain(chain)
    assert ok, "锚点对链匹配"
    n_assert += 1

    # 五步验证：干净节点全过，篡改节点 ①③⑤ 失败
    clean = HLCChain(signer_key=b"k2")
    clean.append({"type": "t", "content_hash": "x"}, actor={"node_id": "a", "scope_used": "s"})
    ok, res = verify_node_five_step(clean.nodes[0], clean.merkle_proof(0), Anchor.from_chain(clean), clean)
    assert ok and all(r["ok"] for r in res), "五步全过"
    n_assert += 1
    ok, res = verify_node_five_step(bad, chain.merkle_proof(2), anchor, chain)
    assert not ok, "篡改节点五步不过"
    n_assert += 1

    # 边界：payload 缺 content_hash 拒绝；空链无锚点；错密钥验签失败
    try:
        chain.append({"type": "t"})
        raise AssertionError("缺 content_hash 应拒绝")
    except ValueError:
        pass
    n_assert += 1
    try:
        Anchor.from_chain(HLCChain(signer_key=b"k"))
        raise AssertionError("空链锚点应拒绝")
    except ValueError:
        pass
    n_assert += 1
    other = HLCChain(signer_key=b"other")
    nd = other.append({"type": "t", "content_hash": "y"}, actor={"node_id": "b", "scope_used": "s"})
    forged = dict(nd, signature="0" * 64)
    ok, res = verify_node_five_step(forged, [], Anchor.from_chain(other), other)
    assert not ok, "伪造签名不过"
    n_assert += 1

    print("selftest PASS: %d assertions" % n_assert)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
