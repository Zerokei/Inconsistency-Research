# 实验 15：第二层控制路径事实原型报告

状态：**passed**。本报告验证静态事实恢复与有界表示，不是漏洞 Detector 准确率报告。

## 结论

- 13 个 development 样本全部编译并提取成功，失败 0。
- 源码事实锚点通过 98/98，完整通过样本 13/13。
- 两次独立运行的 facts 与 materialized capsules 均为 13/13 逐字节一致。
- `approveToken` 与 `Unlock` smoke 均通过；有界截断必须显式列入 `omissions`，不能静默丢弃。
- 本轮模型调用为 0；AI annotation 只有独立 Schema，不能修改静态事实，且必须引用稳定节点。

这里成立的是：在这 13 个已知 development 样本上，统一事实层能稳定恢复入口、caller 主体、参数/状态绑定、实际 guard、effect、调用边、生命周期和 unresolved。它不说明系统已经知道‘谁本应被授权’，也不构成 TP/FP、Recall 或泛化能力结论。

## 规模与有界性

全局索引函数数中位数为 199，最大为 643；单样本 facts 中位数 271.9 KiB，最大 776.4 KiB；materialized capsule 中位数 170.3 KiB，最大 459.1 KiB。

共生成 14 个 capsule：8 个 complete，6 个 truncated；涉及 6 个样本。所有样本使用同一 limit profile，重点上限为 functions=48、call edges=160、data edges=256、guards=128、effects=96。

| 样本 | focus | 索引函数 | 输出函数 | 数据边 | capsule KiB | 边界状态 | unresolved |
|---|---|---:|---:|---:|---:|---|---:|
| sample-27 | `MinterProxyV2.swap(address,uint256,address,address,address,uint256,bytes,bytes)` | 88 | 20 | 256 | 228.1 | truncated | 7 |
| sample-28 | `CurveSwap.approveToken(address,address,uint256)` | 643 | 29 | 256 | 299.1 | truncated | 30 |
| sample-29 | `BranchPort.manage(address,uint256)` | 92 | 6 | 89 | 77.6 | complete | 2 |
| sample-30 | `MIMOProxy.execute(address,bytes)` | 33 | 1 | 36 | 28.9 | complete | 3 |
| sample-31 | `Minter.executeInflationRateUpdate()` | 311 | 5 | 92 | 72.5 | complete | 2 |
| sample-32 | `Unlock.setLockTemplate(address)` | 435 | 32 | 216 | 424.8 | complete/complete | 3 |
| sample-33 | `BGeoToken.mint(uint256,string,address,bytes32[],bytes32[],uint8[])` | 94 | 9 | 140 | 117.7 | complete | 0 |
| sample-34 | `StaxLPStaking.migrateStake(address,uint256)` | 83 | 18 | 256 | 215.4 | truncated | 4 |
| sample-35 | `FlashGovernanceArbiter.assertGovernanceApproved(address,address,bool)` | 423 | 5 | 52 | 54.2 | complete | 5 |
| sample-36 | `MarginTradingHook.updateOrder(uint256,uint256,uint256,address,uint256,uint256)` | 261 | 3 | 256 | 170.3 | truncated | 2 |
| sample-37 | `LockManager.lockOnBehalf(address,uint256,address)` | 199 | 21 | 256 | 227.7 | truncated | 7 |
| sample-38 | `RemoteAddressValidator.validateSender(string,string)` | 43 | 2 | 44 | 34.4 | complete | 0 |
| sample-39 | `Controller.distributeStrategyGainLoss(uint256,uint256)` | 565 | 64 | 256 | 459.1 | truncated | 29 |

截断不是失败伪装：每个上限命中都写入 capsule `omissions`，同时以 `unresolved.kind = truncation` 进入事实层。其他 unresolved 也按 `dynamic_dispatch`、`deployment_binding`、`low_level_target`、`assembly_semantics` 等原因保留，供后续层决定是否补证。

### 未解析与截断统计

| 类型 | 数量 |
|---|---:|
| `assembly_semantics` | 6 |
| `deployment_binding` | 76 |
| `dynamic_dispatch` | 1 |
| `low_level_target` | 5 |
| `truncation` | 6 |
| omission: `data edges` | 6 |
| omission: `forward function expansion reached max_functions or max_depth` | 1 |
| omission: `reverse caller expansion reached max_functions or max_depth` | 1 |
| omission: `variables` | 3 |

## 输入与复现边界

- 11 个样本使用实验 11 已冻结的完整源码目录；2 个样本（sample-28、sample-39）使用当前登记源码的精确字节集合。sample-39 采用登记源码是因为数据集已移除 Gro mock，不能冒充实验 11 的旧冻结目录。
- focus catalog 只给出要构建事实胶囊的函数身份，不含 finding 标题、GT、漏洞描述、预期授权或裁决。它属于 development 导航信息，不是未来 detector 的输入接口。
- 精确 solc-js、Slither 0.11.3、crytic-compile 0.3.11、JSON Schema 依赖和源码树哈希均随结果固定。
- `control-path-facts-v1` 明确不含 expected authorization、escape/blocked 方向或漏洞结论；这些只能在后续语义判断层产生。

## 与 ACTaint 的关系

| 维度 | ACTaint 基线 | 本原型 |
|---|---|---|
| 静态前端 | Slither/BuildCVGraph 先生成关键变量与候选 | 固定 Slither 前端，先生成紧凑全局索引与函数摘要 |
| 缩减方式 | 以合约候选进入 SinkAgent，再由 TaintAgent 形成检测报告 | 围绕指定 focus/effect 按需切片，限制深度与各类节点数，不枚举全部路径 |
| AI 职责 | Sink/Taint 两阶段参与识别与漏洞报告 | 本轮不调用 AI；未来 AI 只能追加引用稳定节点的 annotation |
| 输出语义 | 候选 sink、taint 与漏洞 finding | caller/主体、绑定、guard、effect、调用上下文、生命周期与 unresolved 事实 |
| 授权判断 | 检测阶段可直接形成漏洞主张 | 刻意不包含预期授权和漏洞结论 |
| 大项目边界 | 候选和提示上下文会随合约规模增长 | 全局信息保留为紧凑索引，详细内容由 demand-driven capsule 有界展开，截断显式记账 |

因此，本原型吸收了 ACTaint 的 Slither 静态前端与 dataflow 经验，但把‘稳定事实恢复’从‘漏洞语义判断’中拆出，并用按需切片控制大项目上下文。当前结果不能用来声称优于 ACTaint；两者输出层级不同，必须等第三层授权判断和统一评估完成后才能比较检测效果。

## 已知限制与下一步

1. 13 个样本都是已知 development 样本，事实锚点也是开发期检查；尚无冻结盲测或完整 GT 覆盖。
2. assembly、动态分派、部署地址绑定和外部低级调用仍可能停在 unresolved；静态层不应猜测部署事实。
3. 256 条 data-edge 上限在大型样本中会触发截断；当前 focus-local backward closure 保住了已测关键链，但不能证明所有未知关键链都被保留。
4. 下一步应在不改事实 Schema 的前提下增加 effect 自动选点与跨 focus 排序，再把 capsule 交给独立语义层恢复 expected authorization；AI 若参与，只能输出不可变事实节点上的 annotation。

## 结果入口

- `development/evaluation/summary-v1.json`：本报告的机器可读统计；
- `development/evaluation/fact-coverage-v1.json`：98 项逐案事实锚点；
- `development/evaluation/byte-stability-v1.json`：双跑逐字节比较；
- `development/evaluation/smoke-v1.json`：两个核心 smoke；
- `development/results/control-path-facts-v1/run-index.json`：13 个结果、哈希和规模入口。
