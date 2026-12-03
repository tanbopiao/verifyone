#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evidence_chain.py — 验真·证据链算子（元御·智能体演习证据链白皮书开源实现，2026-12-03）

定位：把「证据链四环」中的归档与验档环节做成可复用算子——资产登记册、
根印哈希链、验档三查、RFC 3161 时间戳锚定。与 replay_ledger（运行时事件链）
同构互补：那边管「判定过程留痕」，这边管「资产证据防篡改」。

核心概念（对应白皮书第五、六节）：
- 资产登记册：逐件资产算哈希入册；根印＝对全部登记资产哈希再算一次总哈希。
- 重封：任何有意变更（回炉补丁、资产扩充或入册）后重算根印，记入沿革。
- 验档三查：① 实件对登记（逐件哈希）② 根印对基底（总哈希对账）③ 未登记资产示警。
- RFC 3161 时间戳：把根印摘要提交 TSA 签发回执，证明内容在 T 时刻已存在；
  验证用 openssl 一条命令。诚实边界：哈希链不防能同时改文件与台账的本地攻击者；
  社区级 TSA 公信力为社区级，商用采信建议升级合规时间戳服务。

用法：
    from evidence_chain import AssetRegistry

    reg = AssetRegistry()
    reg.add_file("reports/e1.json")          # 逐件入册
    reg.seal("E2 落盘后全域重封")             # 重封，记沿革
    ok, detail = reg.verify_archive()         # 验档三查

CLI 自检：
    python3 evidence_chain.py selftest
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


def _file_hash(path, algo="sha256"):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _bytes_hash(data, algo="sha256"):
    return hashlib.new(algo, data).hexdigest()


class AssetRegistry:
    """资产登记册：逐件哈希入册 → 重封算根印 → 验档三查。"""

    def __init__(self, algo="sha256"):
        self.algo = algo
        self.assets = {}       # relpath -> {"hash": ..., "size": ..., "sealed_hash": ...}
        self.history = []      # 重封沿革 [{"seq", "ts", "root", "count", "event"}]
        self.root = None       # 当前根印（总哈希，前 16 位展示用全量保存）

    # ---------- 入册 ----------
    def add_file(self, path, relpath=None):
        relpath = relpath or os.path.relpath(path)
        if relpath in self.assets:
            raise ValueError(f"重复入册：{relpath}")
        self.assets[relpath] = {
            "hash": _file_hash(path, self.algo),
            "size": os.path.getsize(path),
        }
        return self.assets[relpath]["hash"]

    def add_bytes(self, relpath, data):
        if relpath in self.assets:
            raise ValueError(f"重复入册：{relpath}")
        self.assets[relpath] = {
            "hash": _bytes_hash(data, self.algo),
            "size": len(data),
        }
        return self.assets[relpath]["hash"]

    # ---------- 重封 ----------
    def seal(self, event=""):
        """重封：对全部登记资产哈希再算一次总哈希，记入沿革。"""
        if not self.assets:
            raise ValueError("空登记册不重封——没有证据的根印不冒充证据")
        manifest = json.dumps(
            {k: v["hash"] for k, v in sorted(self.assets.items())},
            sort_keys=True, ensure_ascii=False)
        self.root = _bytes_hash(manifest.encode("utf-8"), self.algo)
        self.history.append({
            "seq": len(self.history) + 1,
            "ts": datetime.now(timezone.utc).isoformat(),
            "root": self.root,
            "count": len(self.assets),
            "event": event,
        })
        return self.root

    # ---------- 验档三查 ----------
    def verify_archive(self, base_dir=None):
        """验档三查：逐件对哈希 + 根印对账 + 未登记资产示警。

        返回 (ok: bool, detail: dict)。任一查不过即整体不通过。
        """
        if self.root is None:
            return False, {"error": "从未重封——无根印可验", "drift": [], "unregistered": [],
                           "root_mismatch": True}
        drift, unregistered = [], []
        # ① 实件对登记
        if base_dir:
            for rel, meta in self.assets.items():
                full = os.path.join(base_dir, rel)
                if not os.path.exists(full):
                    drift.append({"asset": rel, "reason": "实件缺失"})
                elif _file_hash(full, self.algo) != meta["hash"]:
                    drift.append({"asset": rel, "reason": "哈希漂移"})
            # ③ 未登记资产示警
            for dirpath, dirnames, filenames in os.walk(base_dir):
                dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
                for name in filenames:
                    full = os.path.join(dirpath, name)
                    rel = os.path.relpath(full, base_dir)
                    if rel not in self.assets:
                        unregistered.append(rel)
        # ② 根印对账
        manifest = json.dumps(
            {k: v["hash"] for k, v in sorted(self.assets.items())},
            sort_keys=True, ensure_ascii=False)
        current_root = _bytes_hash(manifest.encode("utf-8"), self.algo)
        root_mismatch = current_root != self.root
        ok = (not drift) and (not root_mismatch)
        return ok, {
            "drift": drift,
            "root_mismatch": root_mismatch,
            "current_root": current_root,
            "sealed_root": self.root,
            "unregistered": unregistered,  # 示警不判败，但必须亮出来
            "checked": len(self.assets),
        }

    def check(self):
        """check() 协议：可直接登记进 VerifyFacade 聚合判定。"""
        ok, detail = self.verify_archive()
        return {"ok": ok, "detail": json.dumps(detail, ensure_ascii=False)}

    # ---------- RFC 3161 时间戳锚定 ----------
    def timestamp_root(self, tsa_url="https://freetsa.org/tsr",
                       root_file=None, out_file=None):
        """把根印摘要提交 TSA 签发 RFC 3161 回执（需本机 openssl）。

        诚实边界：社区级 TSA 公信力为社区级；商用采信建议升级合规服务。
        返回回执文件路径。网络不可达或 openssl 缺失时抛 RuntimeError。
        """
        if self.root is None:
            raise RuntimeError("从未重封，无根印可锚定")
        tmpdir = tempfile.mkdtemp(prefix="verifyone_ts_")
        root_file = root_file or os.path.join(tmpdir, "root.txt")
        out_file = out_file or os.path.join(tmpdir, "root.tsr")
        with open(root_file, "w") as f:
            f.write(self.root)
        cmd = ["openssl", "ts", "-query", "-data", root_file, "-sha256",
               "-cert", "-out", os.path.join(tmpdir, "root.tsq")]
        subprocess.run(cmd, check=True, capture_output=True)
        cmd = ["curl", "-s", "-H", "Content-Type: application/timestamp-query",
               "--binary-data", f"@{os.path.join(tmpdir, 'root.tsq')}",
               "-o", out_file, tsa_url]
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        return out_file

    def verify_timestamp(self, root_file, tsr_file, ca_file, tsa_cert=None):
        """第三方复核：openssl 一条命令验时间戳回执。"""
        cmd = ["openssl", "ts", "-verify", "-data", root_file, "-in", tsr_file,
               "-CAfile", ca_file]
        if tsa_cert:
            cmd += ["-untrusted", tsa_cert]
        r = subprocess.run(cmd, capture_output=True, text=True)
        return r.returncode == 0 and "OK" in (r.stdout + r.stderr)


def selftest():
    """自检：篡改必现形、根印对账、未登记示警、沿革完整。"""
    import shutil

    results = []

    def check(name, cond):
        results.append((name, cond))
        print(("PASS " if cond else "FAIL ") + name)

    base = tempfile.mkdtemp(prefix="verifyone_ec_")
    try:
        reg = AssetRegistry()
        # 造三件资产
        paths = {}
        for name, content in [("a.txt", "证据甲"), ("b.txt", "证据乙"), ("c.txt", "证据丙")]:
            p = os.path.join(base, name)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            paths[name] = p
            reg.add_file(p, relpath=name)
        root1 = reg.seal("首封")
        check("重封出根印", root1 is not None and len(root1) == 64)
        check("沿革一条", len(reg.history) == 1 and reg.history[0]["count"] == 3)

        ok, d = reg.verify_archive(base_dir=base)
        check("验档三查全绿", ok and not d["drift"] and not d["root_mismatch"])

        # 篡改一件 → 逐件对哈希当场揪出
        with open(paths["b.txt"], "a", encoding="utf-8") as f:
            f.write("被篡改")
        ok, d = reg.verify_archive(base_dir=base)
        check("篡改现形", (not ok) and d["drift"] == [{"asset": "b.txt", "reason": "哈希漂移"}])

        # 未登记资产示警
        with open(os.path.join(base, "d.txt"), "w", encoding="utf-8") as f:
            f.write("账外资产")
        ok, d = reg.verify_archive(base_dir=base)
        check("未登记示警", d["unregistered"] == ["d.txt"])

        # 重封后篡改 → 根印对账不一致
        reg2 = AssetRegistry()
        reg2.add_bytes("x", b"payload")
        root_a = reg2.seal("封一")
        reg2.assets["x"]["hash"] = "0" * 64  # 模拟登记册被改
        ok, d = reg2.verify_archive()
        check("根印对账不一致可发现", (not ok) and d["root_mismatch"])

        # 沿革：缺考不改根印（无变更不重封）
        check("沿革不被空重封污染", len(reg.history) == 1)

        # check() 协议适配（不带 base_dir 只查根印对账，登记册未改应通过）
        r = reg.check()
        check("check 协议返回结构", set(r) == {"ok", "detail"} and r["ok"] is True)

        # 重复入册拒绝
        try:
            reg.add_bytes("a.txt", b"dup")
            check("重复入册拒绝", False)
        except ValueError:
            check("重复入册拒绝", True)

        # 空登记册不重封
        try:
            AssetRegistry().seal()
            check("空登记册不重封", False)
        except ValueError:
            check("空登记册不重封", True)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    failed = [n for n, c in results if not c]
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS")
    return 0 if not failed else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
