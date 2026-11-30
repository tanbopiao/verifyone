import os
import sys
import unittest
import importlib.util

# 仓内自洽：直接按文件路径加载算子核心，不依赖外部仓与 sys.path 多入口。
_BASE = os.path.dirname(os.path.abspath(__file__))

def _load(mod_name, relpath):
    spec = importlib.util.spec_from_file_location(mod_name, os.path.join(_BASE, relpath))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

_verifyone = _load("verifyone_core", "verifyone.py")
VerifyFacade = _verifyone.VerifyFacade


class _StubCheck:
    """check() 协议样例：返回 {'ok': bool, 'detail': str}。"""
    def check(self):
        return {"ok": True, "detail": "恒证探针全绿"}


class _StubRunAll:
    """run_all() 协议样例：聚合型验证器（如圭臬/玄圭闸）。"""
    def run_all(self, target):
        return {"ok": True, "failed": [], "total": 1}


class T(unittest.TestCase):
    def test_all_green_overall_ok(self):
        v = VerifyFacade()
        v.register("心跳", lambda: {"ok": True, "detail": "alive"})
        v.register("聚合闸", _StubRunAll())
        r = v.verify_all()
        self.assertTrue(r["overall_ok"])

    def test_single_failure_blocks_overall(self):
        v = VerifyFacade()
        v.register("绿", lambda: {"ok": True, "detail": "好"})
        v.register("红", lambda: {"ok": False, "detail": "探针掉线"})
        r = v.verify_all()
        self.assertFalse(r["overall_ok"])

    def test_aggregation_contains_each_result(self):
        v = VerifyFacade()
        v.register("甲", lambda: {"ok": True, "detail": "甲过"})
        v.register("乙", lambda: {"ok": False, "detail": "乙败"})
        names = [r["name"] for r in v.verify_all()["results"]]
        self.assertEqual(names, ["甲", "乙"])

    def test_registration_order_irrelevant(self):
        def build(order):
            v = VerifyFacade()
            for name, fn in order:
                v.register(name, fn)
            return v.verify_all()["overall_ok"]
        self.assertTrue(build([("a", lambda: {"ok": True}), ("b", lambda: {"ok": True})]))
        self.assertFalse(build([("a", lambda: {"ok": False}), ("b", lambda: {"ok": True})]))
        self.assertFalse(build([("b", lambda: {"ok": True}), ("a", lambda: {"ok": False})]))

    def test_verifier_exception_counts_as_failed(self):
        v = VerifyFacade()
        v.register("炸裂", lambda: 1 / 0)
        r = v.verify_all()
        self.assertFalse(r["overall_ok"])
        self.assertIn("ZeroDivisionError", r["results"][0]["detail"])

    def test_check_style_verifier_adapted(self):
        v = VerifyFacade()
        v.register("恒证", _StubCheck())
        r = v.verify_all()
        self.assertTrue(r["overall_ok"])
        self.assertEqual(r["results"][0]["detail"], "恒证探针全绿")

    def test_run_all_style_verifier_adapted(self):
        v = VerifyFacade()
        v.register("聚合闸", _StubRunAll())
        r = v.verify_all()
        self.assertTrue(r["overall_ok"])
        self.assertEqual(r["results"][0]["detail"], "全绿")

    def test_duplicate_registration_rejected(self):
        v = VerifyFacade()
        v.register("甲", lambda: {"ok": True, "detail": ""})
        with self.assertRaises(ValueError):
            v.register("甲", lambda: {"ok": True, "detail": ""})

    def test_empty_facade_is_not_ok(self):
        v = VerifyFacade()
        r = v.verify_all()
        self.assertFalse(r["overall_ok"])

    def test_describe(self):
        v = VerifyFacade()
        v.register("甲", lambda: {"ok": True, "detail": ""})
        d = v.describe()
        self.assertEqual(d["name"], "verifyone")
        self.assertEqual(d["verifiers"], 1)

    # ---- 篡改现形：返回结构被篡改的验证器必须现形，不带病聚合出假「通过」 ----

    def test_tampered_return_shape_surfaces(self):
        """验证器返回缺 ok 字段（结构被篡改）→ 聚合时现形为失败，detail 带 TypeError。"""
        v = VerifyFacade()
        v.register("篡改返回", lambda: {"verdict": "pass"})  # 缺 ok
        r = v.verify_all()
        self.assertFalse(r["overall_ok"])
        self.assertIn("TypeError", r["results"][0]["detail"])

    def test_tampered_non_dict_return_surfaces(self):
        """验证器返回非字典（类型被篡改）→ 聚合时现形为失败，不冒充通过。"""
        v = VerifyFacade()
        v.register("篡改类型", lambda: "ok")  # 字符串冒充结果
        r = v.verify_all()
        self.assertFalse(r["overall_ok"])
        self.assertIn("TypeError", r["results"][0]["detail"])

    def test_tampered_verifier_object_is_rejected(self):
        """不可适配对象（协议被篡改）→ 登记即 TypeError 现形，不留隐患。"""
        v = VerifyFacade()
        with self.assertRaises(TypeError):
            v.register("篡改对象", object())


if __name__ == "__main__":
    unittest.main()
