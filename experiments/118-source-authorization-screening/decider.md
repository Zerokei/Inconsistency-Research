# Perplexity Decider 首轮分流

OpenRouter 的 Perplexity Decider 对 8 份冻结请求返回 3 份有效单选。两个开发目标均转交复核，一个条件性近邻被模型暂缓。第 4 份请求返回 HTTP 429，按预先冻结的预算停止，余下 4 份未派发。两个已核实的局部对照均无有效答复。观察到的暂缓只反映模型在所给片段上的判断，尚未测到可核实的审查减量。 [清单](decider-manifest.json) · [原始回执](decider-receipts/) · [逐项结果](decider-results.json)

registry 235 的 4 个开发项目各取一对，共 4 个开发目标、2 个条件性近邻和 2 个已核实的局部对照。其中 7 个来自实验 117 保留的 59 个入口，另补入一个实验 117 已暂缓的 ERC721 selector 回调作为对照。已核实对照的结论只约束此次题目涉及的效果。选材时已知这些结论。 [实验 117](../117-source-authorization-triage/README.md) · [实验 116](../116-cross-contract-source-authorization/README.md)

| 项目与入口 | 参考 | 冻结包上下文 | Decider 结果 | 分流 |
|---|---|---|---|---|
| Decent · `UTB.receiveFromBridge` | 开发目标 #81 | 无已标记截断 | `concern` 0.788 | 转交 |
| Decent · `DecentBridgeAdapter.bridge` | 条件性近邻 | 依赖截断 | `compliant` 0.940 | 暂缓 |
| Gondi · `LiquidationDistributor.distribute` | 开发目标 #83 | 无已标记截断 | `concern` 0.767 | 转交 |
| Gondi · `AuctionLoanLiquidator.onERC721Received` | 已核实的局部对照，来自实验 117 暂缓集合 | 无已标记截断 | HTTP 429 | Decider 无判定 |
| PoolTogether · `RngRelayAuction.rngComplete` | 开发目标 #115 | 依赖截断 | 未派发 | 保留复核 |
| PoolTogether · `PrizePool.closeDraw` | 条件性近邻 | 依赖截断 | 未派发 | 保留复核 |
| Vader · `Pools.lockUnits` | 开发目标 #133 | 无已标记截断 | 未派发 | 保留复核 |
| Vader · `Pools.unlockUnits` | 已核实的局部对照 | 无已标记截断 | 未派发 | 保留复核 |

三个有效答复均来自 `perplexity/pplx-decider-v1.3-20261112`。服务合计回报 13,532 输入 token、3 输出 token，费用为 0。题目只询问同一接收入口的来源授权，按最高概率选项分流。`concern` 和 `insufficient` 转交，`compliant` 和 `out_of_scope` 暂缓。缺答不会新增暂缓。实际暂缓的 Decent 近邻在有效 UTB 配置下具有来源守卫，服务只返回选项，未对该配置或依赖截断作说明。 [题目](decider-questions.json) · [源码守卫](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTBOwned.sol#L11)

每份请求固定模型及题目，状态只含接收入口、生产调用点及其解析方式、上下文完整性标记、原始公开生产源码片段与中性文件坐标。参考结论留在本地清单。服务请求采用实验 79/80 的同一 OpenRouter Decisions 接口及凭据配置，单次串行派发。 [冻结请求](decider-requests.json) · [既有服务协议](../79-decider-path-census/PROTOCOL.md)

只读复核请求、回执与结果。

```sh
uv run --offline --no-cache --no-sync python -B experiments/118-source-authorization-screening/decider.py score
uv run --offline --no-cache --no-sync pytest -q experiments/118-source-authorization-screening/decider_test.py
```

从对应实验的独立输出目录重建请求时，运行 `decider.py prepare --retained XCC117/packets --baseline XCC116/packets`。该命令校验冻结包和请求字节。首次在线派发入口为 `decider.py run`。该入口遇到已归档的失败或不确定派发会停止，保留原运行记录。
