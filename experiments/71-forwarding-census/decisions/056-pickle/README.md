# 056 Pickle Finance V-1 的计数裁决

2026-11-20，实验 71 沿用 v5。056 保留在 GT 中，归类为“外部合约身份认证缺失”。**实验 71 对这一根因的命中数为 0。** 已撤回把 `delegatecall` 作为中间调用帧的 v6 扩展。[GT 案例详情](../../../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/description/index.html)

Controller 的普通提款会核对登记的 Jar。换仓入口 `swapExactJarForJar` 却信任调用者传入的 `_fromJar` 和 `_toJar`，只对白名单中的转换器地址做核验。两端金库是否具备受信身份，决定了这次换仓是否可以信任其份额和资产接收方。该问题可直接从入口和协议的 Jar 登记逻辑核查。

registry 204 单项目复测使用 3 份冻结源码。v5 得到 1 个入口、1 条路径，覆盖转换器末段。v6 得到 3 个入口、3 条路径，其中 1 条把登记入口和转换器末段条件性地连在一起。该结果验证了跨帧分析能力；转换器的部署绑定仍待核实，两端 Jar 的身份缺口也未被识别。基于这个结果扩展 Detector 或增加 GT 命中数，均缺乏依据。[v5 报告](../../v5/REPORT.md) · [单项目原始结果](result.json) · [当时的运行清单](manifest.json)

原始结果中 `gt_complete_conditional_path_ids` 记录的是入口到指定调用点的结构路径。两份 JSON 按原始字节归档，历史复测仅覆盖 056。
