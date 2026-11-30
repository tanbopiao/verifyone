# 验真 · 统一验证门面（verifyone）

道统算子谱单算子仓：`verifyone` 及其全量用例。总谱（17 枚算子 + 总控进化 + MCP 门面）见 [daotong-ops 总仓](https://github.com/tanbopiao/daotong-ops)。

## 定名语义
- 道统出处：验证合一
- 工程映射：聚合恒证/圭臬/玄圭的统一验证入口

## 这是什么

`VerifyFacade` 把散落各处的验证器聚合成**一个总判定入口**：登记多个验证器（不同协议自动适配），`verify_all()` 一次跑完全部并聚合——**任一失败即整体不通过**，无验证器视为未验证（不通过）。

三种验证器协议，鸭子类型自动适配：

| 协议 | 形态 | 返回 |
| --- | --- | --- |
| plain | 可调用对象 | `{"ok": bool, "detail": str}` |
| check() | 带 `.check()` 方法的实例 | `{'ok': bool, ...}` 或真值 |
| run_all() | 带 `.run_all()` 方法的聚合型验证器 | `{"ok": bool, "failed": [...]}` |

行为约定：
- **重名拒绝**：`register()` 同名验证器直接 `ValueError`，只增不覆盖；
- **异常计败**：验证器自身抛异常视同验证失败（detail 带异常类型），不炸总判定；
- **空门面不通过**：没有登记任何验证器时 `overall_ok=False`——「未验证」不冒充「已验证」。

## 快速开始

```bash
git clone https://github.com/tanbopiao/verifyone.git
cd verifyone

# 端到端演示：三类协议登记 → 聚合判定 → 逐项结果
python3 examples/demo.py

# CLI：demo 演示 / self 自检
python3 verifyone_cli.py demo
python3 verifyone_cli.py self

# 全量测试（10 用例）
python3 -m unittest discover -s . -p "test_*.py"
```

## 用法示例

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

零第三方依赖：纯 Python 标准库，单文件 `verifyone.py` 即用，可直接嵌入现有验证流程。

## 六件套

| 件 | 位置 |
| --- | --- |
| 真实可运行核心 | `verifyone.py` |
| 测试 | `test_verifyone.py`（10 用例，含重名拒绝/异常计败/登记序无关） |
| 工具 | `verifyone_cli.py`（demo / self 子命令） |
| 样例 | `examples/demo.py` |
| 文档 | 本 README |
| 许可证 | `LICENSE`（MIT） |

## 保存价值与利用方案

- **保存价值**：道统算子谱「验证合一」位——把恒证（算子自检）、圭臬（规则闸）、玄圭（台账校验）等异构验证器统一到一个聚合入口，是总谱 17 算子的验收面。
- **利用方案**：作为 daotong-ops 总谱与各单算子仓的统一验收门面；任何新算子仓落位后，向本门面注册即纳入统一自检；也可独立用于任意多验证器聚合场景（发布前检查、部署后探针、CI 终验）。

MIT Licensed
