#!/usr/bin/env python3
"""验真 CLI —— 统一验证门面命令行入口（verifyone）

子命令：
  demo    端到端演示：登记三类协议验证器，聚合为总判定
  self    自检：门面自身行为断言（重名拒绝/异常计败/空门面不通过）

零第三方依赖，纯 Python 标准库。
"""
import argparse
import os
import sys

from verifyone import VerifyFacade


def _file_exists_verifier(path):
    """文件存在性验证器：存在即过。"""
    def check():
        ok = os.path.isfile(path)
        return {"ok": ok, "detail": f"{path} {'存在' if ok else '缺失'}"}
    return check


def _demo():
    v = VerifyFacade()
    v.register("心跳", lambda: {"ok": True, "detail": "alive"})
    v.register("check协议", _CheckStyle())
    v.register("run_all协议", _RunAllStyle())
    v.register("必炸验证器", lambda: 1 / 0)          # 异常计败，演示容错
    import tempfile, os as _os
    v.register("文件存在", _file_exists_verifier(_os.path.join(_os.path.dirname(__file__), "verifyone.py")))
    r = v.verify_all()
    for item in r["results"]:
        mark = "PASS" if item["ok"] else "FAIL"
        print(f"  {mark}  {item['name']}: {item['detail']}")
    print(f"总判定: {'通过' if r['overall_ok'] else '不通过'}（必炸验证器按设计计败）")
    return 0


class _CheckStyle:
    def check(self):
        return {"ok": True, "detail": "check() 协议适配正常"}


class _RunAllStyle:
    def run_all(self, target):
        return {"ok": True, "failed": [], "total": 1}


def _self():
    """自检断言：任何一条不过即退出码 1。"""
    checks = []

    def case(name, fn):
        try:
            fn()
            checks.append((name, True, ""))
        except AssertionError as exc:
            checks.append((name, False, str(exc)))
        except Exception as exc:                       # 意外异常也计败
            checks.append((name, False, f"{type(exc).__name__}: {exc}"))

    def _dup():
        v = VerifyFacade()
        v.register("甲", lambda: {"ok": True, "detail": ""})
        try:
            v.register("甲", lambda: {"ok": True, "detail": ""})
        except ValueError:
            return
        raise AssertionError("重名登记未被拒绝")

    def _exc():
        v = VerifyFacade()
        v.register("炸", lambda: 1 / 0)
        assert v.verify_all()["overall_ok"] is False

    def _empty():
        assert VerifyFacade().verify_all()["overall_ok"] is False

    def _order():
        def build(order):
            v = VerifyFacade()
            for n, f in order:
                v.register(n, f)
            return v.verify_all()["overall_ok"]
        assert build([("a", lambda: {"ok": True}), ("b", lambda: {"ok": False})]) is False
        assert build([("b", lambda: {"ok": False}), ("a", lambda: {"ok": True})]) is False

    case("重名拒绝", _dup)
    case("异常计败", _exc)
    case("空门面不通过", _empty)
    case("登记序无关", _order)

    ok = True
    for name, passed, detail in checks:
        print(f"  {'PASS' if passed else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")
        ok = ok and passed
    print(f"自检: {'全绿' if ok else '存在失败'}")
    return 0 if ok else 1


def _hlc():
    """HLC 确权链演示＋自检：建链 → 锚点 → 五步验证 → 篡改现形。"""
    from hlc import Anchor, HLCChain, verify_node_five_step

    chain = HLCChain(signer_key=b"demo-key")
    for i in range(3):
        chain.append({"type": "truth_asset", "content_hash": "sha256:demo%02d" % i},
                     actor={"node_id": "local-00%d" % i, "scope_used": "truth:write:self"},
                     execution={"risk_level": "low", "contract_check": "passed"})
    anchor = Anchor.from_chain(chain)
    ok, res = verify_node_five_step(chain.nodes[0], chain.merkle_proof(0), anchor, chain)
    for r in res:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  五步·{r['step']}: {r['detail']}")
    print(f"五步独立验证: {'通过' if ok else '不通过'}（锚点 merkle_root={anchor.data['merkle_root'][:16]}…）")
    chain.nodes[1]["payload"]["content_hash"] = "sha256:evil"
    print(f"篡改扫描: 首个坏节点@{chain.tamper_scan()}（篡改现形）")
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="verifyone", description="验真 · 统一验证门面 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="端到端演示")
    sub.add_parser("self", help="门面自检")
    sub.add_parser("hlc", help="HLC 确权链演示（建链/锚点/五步验证/篡改现形）")
    args = parser.parse_args(argv)
    if args.cmd == "demo":
        return _demo()
    if args.cmd == "hlc":
        return _hlc()
    return _self()


if __name__ == "__main__":
    sys.exit(main())
