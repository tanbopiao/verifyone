# Agent 自装手册（agent-setup）

给智能体/Agent 看的接入手册：按顺序执行以下步骤，即可完成 验真 VerifyOne 的安装、接入与验证，无需人工干预。

## 第 0 步 · 确认环境

- Python ≥ 3.8
- 可选：`pip` 可用（用于安装）

```bash
python3 --version
```

## 第 1 步 · 安装

```bash
pip install verifyone
```

或从源码运行（克隆本仓后进入目录即可）。

## 第 2 步 · 验证安装

按 `README.md` 的「快速开始」节运行演示；能正常输出即为接入成功。

## 第 3 步 · 接入使用

## 最小用法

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

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 安装后找不到命令入口 | 确认 `python3` 在 PATH 中；或从源码运行 |
| 验证脚本报错 | 按报错信息检查依赖；组件本体零第三方依赖的仓直接重跑 |
