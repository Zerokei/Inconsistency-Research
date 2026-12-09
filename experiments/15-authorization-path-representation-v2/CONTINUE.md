# 实验 15 接续

状态：第二层控制路径事实原型已经实现并完成 13 条 development 验证。

## 已完成

- 固定 Slither 0.11.3 / crytic-compile 0.3.11 / jsonschema 4.25.1 与精确 solc-js 版本；
- `control-path-facts-v1` 与只读 `control-path-annotation-v1` Schema；
- 紧凑全局函数索引、函数摘要、focus/effect 驱动的跨函数有界切片；
- caller principal、caller-context、参数/状态绑定、guard、effect、调用边、生命周期和 unresolved；
- 13/13 编译提取成功，98/98 事实锚点通过；
- 两次完整运行的 facts/capsules 13/13 逐字节一致；
- `approveToken` 与 `Unlock` smoke 通过；
- 14 个 capsule 中 6 个触发有界截断，全部在 `omissions` 和 `unresolved` 中显式记录；
- 本轮 0 模型调用，未修改数据集、GT、分类、实验 10/11/14 或网页。

最终入口：

- `development/REPORT.md`：结论、规模、失败边界及与 ACTaint 的差异；
- `development/evaluation/summary-v1.json`：机器可读汇总与输入哈希；
- `development/results/control-path-facts-v1/run-index.json`：13 条事实与 capsule 索引；
- `README.md`：实现边界与复现方法；
- `manifest.json`：实验状态和固定版本。

## 不要误读

- 98/98 是开发期源码事实锚点，不是漏洞检出率；
- focus catalog 是 development 导航，不是 Detector 输入；
- facts 中没有 expected authorization、escape/blocked 或漏洞结论；
- 6 个 truncated capsule 仍保留关键已测链，但不能据此证明所有未知链都能在 256 条 data edge 内保留；
- 旧 `AUTHORIZATION-PATH-V2-DRAFT.md` 与 `evaluation/design/` 是早期混合语义设计历史，不是当前实现 Schema。

## 下一步建议

1. 在冻结 `control-path-facts-v1` 语义的前提下设计自动 effect 选点，避免依赖 development focus catalog；
2. 用未参与开发的样本验证候选排序、截断策略和 unresolved 召回，不先加入 expected authorization；
3. 另建第三层授权语义实验，从不可变 facts/capsule 恢复 expected authorization，并保留 evidence ceiling；
4. 第三层完成后再做统一 GT 的 TP/FN/FP 评估，并与 ACTaint 比较；本实验本身不能声称优于 ACTaint。
