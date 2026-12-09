# A2 分流前补证回测

Scanner 0.3.1 在发出 Decider 请求前核对已识别的调用边、上游调用、依赖及源码片段。超过关系数量上限时，先尝试在同一份源码与现有字符和片段预算内补齐。剩余缺口出现在入口的 `stages` 和报告的待完成项中。补完的任务走原来的四选一分流。局部源码是否装齐和 Decider 对授权的解释分别验证。

本次源码按 Scanner 报告的 `implementation_sha256` 算法得到 `39ae14bb888e0c7b5b8ff6e3e5ffc24b45c3bea9756d1f35e5503d40d8efcd35`。A1、B3 的旧分流排除入口也通过当前审阅入口离线回放，分别有 96 和 54 个返回 `filtered_decider`。

## 两批冻结输入

| 输入 | 核验方法 | 结果 |
|---|---|---|
| 实验 129，registry_version 235，87 个历史入口 | 从 128 的冻结源码重新组包；核对 87 个包、请求和 Decisions 回执指纹，用同一输入分别走历史和现行代码 | 47 个完整包的路由全部一致（27 暂缓，20 送审）。40 个不完整包在历史流程中进入 Taint 队列，新版逐项停在取证阶段，模型阶段数为零。原选择为 25 个 compliant、2 个 out_of_scope、13 个 concern。 |
| 实验 256，registry_version 252，99 个项目 | 从源码重建 383 个原始入口、91 个分流候选；比较全部任务包、分流请求及双臂终审请求的字节，并回放本地回执 | 91 个包均完整，57 个暂缓、34 个送审，全部路由一致。新版终审臂 32 份有效裁决、2 份输出截断。 |

两批有重复入口。对前一批的 40 个不完整包，后一批按相同任务 ID 全部找到了完整包。正常 Decider 分流后 **28 个暂缓、12 个送审**。补齐这些真实输入采用的是后续历史版本已有的取证规则；本次回测运行这两个阶段各自的实现，未向模型发送请求。[40 个入口及逐项缺口](receiver-preflight-results.json) · [实验 131 的组包改进](../../experiments/131-receiver-context-budgets/README.md) · [实验 256 的模型回执](../../experiments/256-receiver-paired-corpus/outcomes.json)

## 存疑案例与对照

| 入口 | 0.3.1 使用 256 输入的正常路由 | 能定位到的原因 |
|---|---|---|
| #144 Vader，Pools.removeLiquidity | compliant，暂缓，仍为 FN | 129 旧包仅收录 32/69 条依赖。256 完整包的 evidence-0001 与 0002 已分别给出 Pools 入口和 Router 调用返回后的补偿计算、存款记录更新及转账；0011 和 0013 给出两个相关函数的实现。Decider 收到了这些片段，选择了 compliant。回执只记录选项及分数，归因止于分流阶段。[256 输入](../../experiments/256-receiver-paired-corpus/packets/xcc116-bab84b1e187848dc9ca68587.json) |
| #80 Decent，DecentEthRouter.bridgeWithPayload | concern，送审，终审未决 | 在完整输入上分流放行。终审对启用费用时能否适用同一收费义务及下游路径能否完成仍有疑问。[两案复核](../../experiments/253-receiver-normal-replay/REPORT.md) |
| #84 Gondi，Pool 回调入口 | compliant，暂缓；边界案例 | 包内有被接受调用者名单和角色登记片段。该案例单列在 13 个冻结目标之外。[243 取证记录](../../experiments/243-receiver-registry-role-evidence/REPORT.md) |
| #109 MIMO，MIMOProxyFactory.deployFor | concern，送审，新臂 confirmed | 项目仍含未解析调用点，当前候选的接收入口、调用点和登记关系均完整。继续按候选判断材料是否就绪。[源码及回执对照](pairs.md) |

另用本地合成项目验证这次新加的补取分支。33 条可定位生产调用边起初只装入 32 条，新版在 48,000 字符预算内装齐 33 条并构造分流输入。放入超出字符预算的函数后，静态和离线命令均报告待补证，保留入口与缺口。独立测试还覆盖缺少覆盖记录、源码位置缺失，以及完整包上的四种分流选项。[回归测试](../tests/test_receiver_preflight.py)

## 离线复核

在研究仓库根执行。第一步创建临时工作目录，实验 128 会打印其下的实际归档目录。

```sh
work=$(mktemp -d)
node experiments/128-receiver-exclusion-proofs/rebuild.cjs --packets-parent "$work"
uv run --offline python Scanner/validation/receiver_preflight.py . "$work"/caller-triage-*/review > "$work/earlier.json"
diff -u Scanner/validation/receiver-preflight-results.json "$work/earlier.json"
uv run --offline --project Scanner python Scanner/validation/pairs.py . --detectors A2 --output "$work/a2.json"
(cd Scanner && uv run --offline python -m unittest discover -s tests)
```
