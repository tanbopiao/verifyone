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


## Agent 一键接入

给智能体/Agent 用的最短路径：

```bash
# 1. 安装
pip install verifyone

# 3. 验证（从源码克隆本仓后）
# 见 README 快速开始
```

完整自装手册（环境确认 → 安装 → 接入方式 → 验证 → 常见问题）见 **[docs/agent-setup.md](docs/agent-setup.md)**。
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

## 证据链算子（evidence_chain，v0.2.0 新增）

`evidence_chain.py` 是[元御·智能体演习证据链白皮书](https://www.huodouai.com/whitepaper/evidence-chain-whitepaper-20261117.html)的开源实现：资产登记册、根印哈希链、验档三查、RFC 3161 时间戳锚定。

```python
from evidence_chain import AssetRegistry

reg = AssetRegistry()
reg.add_file("reports/e1.json")     # 逐件入册
reg.seal("E2 落盘后全域重封")        # 重封算根印，记沿革
ok, detail = reg.verify_archive()    # 验档三查：逐件对哈希＋根印对账＋未登记示警
```

- **验档三查**：任何一件资产被改动，逐件对哈希当场报漂移；登记册被改，根印对账不一致即失败；账外资产示警亮出（不判败但必须可见）。
- **重封沿革**：每次有意变更后重算根印入沿革；缺考与失败轮次不改根印，空登记册不重封。
- **RFC 3161 时间戳**：`timestamp_root()` 把根印摘要提交 TSA 签发回执，`verify_timestamp()` 用 openssl 一条命令第三方复核。诚实边界：哈希链不防能同时改文件与台账的本地攻击者；社区级 TSA 公信力为社区级，商用采信建议升级合规时间戳服务。
- **门面适配**：`AssetRegistry.check()` 实现 check() 协议，可直接登记进 `VerifyFacade` 聚合判定。

自检：`python3 evidence_chain.py selftest`（10 例）。

## HLC 确权链算子（hlc，v0.3.0 新增）

`hlc.py` 是[协议鉴权与分布式哈希链技术白皮书 V1.0](https://www.huodouai.com/whitepaper/protocol-auth-hashchain-whitepaper-v1.0.html)（体系自有，2026-09-06 定稿）的开源实现：身份绑定确权链、Merkle 证明逐点验证、锚点文件信任根、五步独立验证。

```python
from hlc import HLCChain, Anchor, verify_node_five_step

chain = HLCChain(signer_key=b"writer-secret")
chain.append({"type": "truth_asset", "content_hash": "sha256:..."},
             actor={"node_id": "local-001", "scope_used": "truth:write:self"})
anchor = Anchor.from_chain(chain)      # 锚点：height/tip/merkle_root，原子写盘
anchor.write("ANCHOR.json")

proof = chain.merkle_proof(0)
ok, results = verify_node_five_step(chain.nodes[0], proof, anchor, chain)
```

- **节点即证据链**：每个 HLC 节点绑定 actor（节点身份＋scope＋会话）＋ payload（内容摘要）＋ execution（执行校验记录），单写者线性 prev 链，篡改任一节点后续哈希全不匹配。
- **验证去中心化**：任何人拿锚点根哈希，凭 merkle_proof 即可独立验证任意节点——不信任写入者、不信任存储节点，只信数学。
- **五步独立验证**：①重算节点哈希 ②验签 ③Merkle 证明对锚点根 ④身份规则校验 ⑤prev 连续与时间戳单调。
- **篡改定位**：`tamper_scan()` 报告首个坏节点高度；`Anchor.matches_chain()` 察觉链增长与锚点过期。
- **诚实边界**：签名为 HMAC-SHA256 规则级不可否认（标准库无非对称签名，Signer 协议留口可接 Ed25519）；身份校验为字段级规则校验，不替代真实 mTLS/JWT 基础设施；写入模型仅单写者线性链，Raft/DAG 共识不在包内；锚点公信力取决于根哈希分发渠道。
- **门面适配**：`verifyone_cli.py hlc` 子命令一键演示（建链→锚点→五步→篡改现形）。

自检：`python3 hlc.py selftest`（18 断言）。

## 六件套

| 件 | 位置 |
| --- | --- |
| 真实可运行核心 | `verifyone.py`（统一验证门面）＋ `evidence_chain.py`（证据链算子）＋ `hlc.py`（HLC 确权链算子） |
| 测试 | `test_verifyone.py`（10 用例，含重名拒绝/异常计败/登记序无关）＋ `tests/test_evidence_chain.py`（14 用例）＋ `tests/test_hlc.py`（18 用例） |
| 工具 | `verifyone_cli.py`（demo / self / hlc 子命令） |
| 样例 | `examples/demo.py` |
| 文档 | 本 README |
| 许可证 | `LICENSE`（MIT） |

## 保存价值与利用方案

- **保存价值**：道统算子谱「验证合一」位——把恒证（算子自检）、圭臬（规则闸）、玄圭（台账校验）等异构验证器统一到一个聚合入口，是总谱 17 算子的验收面。
- **利用方案**：作为 daotong-ops 总谱与各单算子仓的统一验收门面；任何新算子仓落位后，向本门面注册即纳入统一自检；也可独立用于任意多验证器聚合场景（发布前检查、部署后探针、CI 终验）。

MIT Licensed

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope 作品页</a></p>
<!-- PORTAL:END -->


## Contact / 联系

- Email: [195162494@qq.com](mailto:195162494@qq.com)
- Website / 官网: [huodouai.com](https://www.huodouai.com)


## FAQ

**What is verifyone?**
VerifyOne (verifyone) — 统一验证入口 VerifyFacade：聚合多个验证器，verify_all() 一次跑完并聚合，任一失败即整体不通过. It is an original work of the tanbopiao preservation network, aligned with the network's curation standard and actively maintained.

**Who maintains this repository?**
The [tanbopiao preservation network](https://github.com/tanbopiao) — maintainer site: [huodouai.com](https://huodouai.com).

**Is this part of a larger network?**
Yes. It belongs to the [tanbopiao preservation network](https://github.com/tanbopiao), whose curation standard this repository follows; see [huodouai.com](https://huodouai.com) for the maintainer site.
