#!/usr/bin/env python3
"""端到端演示：验真统一验证门面（verifyone）

走完一条完整链路：登记三类协议验证器（plain / check() / run_all()）
→ 聚合判定 → 查看逐项结果。看完输出，门面的聚合与容错行为就清楚了。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from verifyone import VerifyFacade  # noqa: E402


class HealthCheck:
    """check() 协议验证器样例。"""
    def check(self):
        return {"ok": True, "detail": "恒证探针全绿"}


class AggregateGate:
    """run_all() 协议验证器样例（聚合型闸）。"""
    def run_all(self, target):
        return {"ok": True, "failed": [], "total": 2}


def main():
    v = VerifyFacade()

    # 1) plain 协议：返回 {'ok': bool, 'detail': str}
    v.register("心跳", lambda: {"ok": True, "detail": "alive"})

    # 2) check() 协议：鸭子类型自动适配
    v.register("恒证探针", HealthCheck())

    # 3) run_all() 协议：聚合型验证器自动适配
    v.register("聚合闸", AggregateGate())

    # 4) 验证器自身崩坏 → 计失败，不炸总判定
    v.register("必炸验证器", lambda: 1 / 0)

    # 5) 真实文件存在性验证
    target = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "verifyone.py")
    v.register("核心文件存在", lambda: {"ok": os.path.isfile(target),
                                       "detail": f"{os.path.normpath(target)} 存在" if os.path.isfile(target) else "核心文件缺失"})

    # 聚合判定
    r = v.verify_all()
    print("验真 · 统一验证门面 演示")
    print("-" * 46)
    for item in r["results"]:
        mark = "PASS" if item["ok"] else "FAIL"
        print(f"  {mark}  {item['name']}: {item['detail']}")
    print("-" * 46)
    print(f"总判定: {'通过' if r['overall_ok'] else '不通过'}"
          f"（必炸验证器按设计计败，总判定随之不通过——任一失败即整体不通过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
