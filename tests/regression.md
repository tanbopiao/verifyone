# 回归用例沉淀（verifyone）

本文件记录历次修复对应的回归用例，防止同类问题复发。回归用例随 `test_verifyone.py` 常驻执行。

## R1 · 测试路径自洽回归（2026-11-30）

- **问题**：初版 `test_verifyone.py` 从总谱仓拷贝时保留了外部目录假设（`_BASE` 指向仓外、依赖 guinie 仓源码），导致本仓内 `python3 -m unittest discover` 直接 error——六件套的「测试」件名存实亡。
- **修复**：`_BASE` 改为本仓根；移除对 guinie 外部仓的加载依赖，`_StubGate` 改为仓内 `run_all()` 协议样例。
- **回归用例**：`test_all_green_overall_ok`（含 run_all 协议适配）、`test_run_all_style_verifier_adapted`——任何再引入外部路径假设或破坏三协议适配的改动会当场失败。

## R2 · 篡改现形回归（2026-11-30）

- **约定**：验证器返回结构被篡改（缺 `ok` 字段、非字典）或对象协议被篡改（不可适配）时，适配层必须当场 `TypeError` 现形，不允许带病聚合出假「通过」。
- **回归用例**：`test_tampered_return_shape_is_rejected`、`test_tampered_non_dict_return_is_rejected`、`test_tampered_verifier_object_is_rejected`。

## R3 · 测试模块副本缺失回归（2026-12-08）

- **问题**：v0.2.0 发布时 `tests/test_evidence_chain.py` 依赖 `tests/evidence_chain.py` 模块副本，但该副本从未入库——干净克隆上证据链单测直接 FileNotFoundError，六件套「测试」件在发布物上名存实亡。
- **修复**：补齐 `tests/evidence_chain.py` 模块副本；本刀新增的 `tests/test_hlc.py` 直接以仓根为加载路径，不再复制副本，两类加载方式并存以兼容既有用例。
- **回归口径**：干净克隆上 `python3 -m unittest discover -s tests` 必须全绿；发版前检查测试所依赖的每个文件路径均在 git 追踪内。
