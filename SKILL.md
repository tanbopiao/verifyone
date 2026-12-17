---
name: verifyone
description: 多源事实核验的统一入口：交叉验证、逐条挂接来源
---

# 验真 VerifyOne

当需要多源事实核验的统一入口相关能力时使用（智能体治理、智能体安全、权限管控、事实核验）。

## 用法

```bash
pip install verifyone
# 见 README 快速开始
```

```python
from verifyone import VerifyFacade

v = VerifyFacade()
v.register("心跳", lambda: {"ok": True, "detail": "alive"})
v.register("探针", SomeProbe())          # 带 .check() 的实例，自动适配
v.register("聚合闸", SomeGate())          # 带 .run_all() 的聚合闸，自动适配

r = v.verify_all()
if not r["overall_ok"]:
    for item in r["results"]:
        if not item["ok"]:
            print("未过项:", item["name"], item["detail"])
```

详细接入手册见 `docs/agent-setup.md`。
