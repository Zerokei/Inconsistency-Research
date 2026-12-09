# Principal Binding Detector 的逐步覆盖路线

状态：proposed staged roadmap。它不修改正式 GT 分类，也不表示任何版本已经达到相应检出率。

## 1. 先冻结最终目标

本 Detector 的最终边界不是实验 52 v1 的全部 20 条记录，而是：

> 实现中已经存在一项授权、资格、权益或效果关系，并且其中承载主体身份的地址槽位绑定到了错误的地址表达式、状态键或来源；修复不需要发明一项全新的授权政策，也不需要改变对象、额度、生命周期或动态调用语义。

按语义家族去重后，当前 GT 中的最终目标为 **10 个家族、8 个项目、14 条记录**：

1. Ethena M-01；
2. Lens M-08；
3. TraitForge M17；
4. TraitForge H6；
5. Malt M-05；
6. Olas H-02；
7. BendDAO H-07；
8. Vault H-04；
9. Vader USDV origin family；
10. Vader VADER origin family。

Vader 两个家族分别在 `vader-h14`、`vader-m1`、`vader-m11` 中重复登记。它们在主指标中各只算一个语义家族，不能用六条记录虚增样本量；六条记录只用于检查跨 case 投影一致性。

## 2. 版本阶梯

### PB-0：局部授权决定中的主体错绑

当前 smoke，对应已经冻结的 focused v2。

新增并累计覆盖：

- Ethena M-01：限制政策检查 caller/receiver，而遗漏实际 share owner；
- Lens M-08：Guardian 状态读取 operator，而不是实际 NFT owner；
- TraitForge M17：授权查询使用 operator，而不是真实 owner。

这一版只要求处理同一局部 decision 中显式可见的主体参数，不处理跨入口状态键、来源 provenance 或效果 recipient。

完成门槛：新增 3/3；每案合法近邻均能区分；RabbitHole H-01、MIMO H-04、Visor V-1 不得被错误解释为本机制。

### PB-1：跨关系恢复 principal slot

在 PB-0 全量回归的基础上新增：

- TraitForge H6：已配置 `allowedCaller` 与实际 `onlyOwner` 所要求主体不一致；
- Malt M-05：写入与读取同一区块政策时使用 caller/account 两个不同主体键；
- Olas H-02：把配置中的期望来源当成本次实际来源传入验证。

这一版增加三项一般能力：配置角色解析、跨入口状态键配对、观测来源与期望来源的 provenance 区分。它仍然只处理授权决定，不处理效果接收者。

完成门槛：新增 3/3、累计 6/6、PB-0 零回退；TraitForge M8 这类缺失合法执行路径不得被误判为“检查错主体”。

### PB-2：授权主体与效果主体的绑定

在 PB-1 全量回归的基础上新增：

- BendDAO H-07：结算效果交给当前 caller，而既有权益属于 `lastBidder`；
- Vault H-04：手续费份额 mint 给 caller 选择的 recipient，而既定权益属于配置受益人。

这一版首次从“谁通过检查”扩展到“谁实际承受效果”，要求把 entitlement producer 与资产/份额 recipient 连起来。

完成门槛：新增 2/2、累计 8/8、PB-0/PB-1 零回退；Centrifuge M-04、Revert Lend H-04、Vader V2 H-21 这类完全缺少 caller→权利人关系的案例不得仅凭第三方效果被归入本机制。

如果覆盖这两案必须新增一套与 principal slot 无关的规则，则停止合并，把 effect-subject 拆为独立 Detector，而不是在 Prompt 中加入专案规则。

### PB-3：简单调用边界中的付款/效果主体

在 PB-2 全量回归的基础上新增两个去重后的 Vader 家族：

- Vader USDV origin family；
- Vader VADER origin family。

这一版只增加直接可见的 `tx.origin` / `msg.sender` / callee / payer / recipient 绑定，不处理 calldata 尾缀、self-delegatecall 或 hook 中的动态身份恢复。

完成门槛：新增 2/2 语义家族、累计 10/10；六条登记记录的投影结果一致；此前八个家族零回退。

## 3. 明确不进入这条路线的案例

以下案例即使语义上与“主体”相关，也不作为 PB-0 至 PB-3 的后续目标：

| 案例 | 去向 | 原因 |
|---|---|---|
| Axelar M-06、Maia H-02 | `scope_or_context` / identity-domain Detector | 缺失的是链域与地址的复合身份范围。 |
| TIME/ERC2771 V-1、Holograph M-01 | 动态 caller-context 专项 | 需要 calldata 尾缀、delegatecall 或 hook 上下文恢复。 |
| INIT Capital H-01、Yield Router allowance | `scope_or_context` / object-binding Detector | 检查对象与实际作用对象不一致，不是单纯地址主体槽位错绑。 |

完全缺少 caller→owner/payer/receiver 授权关系的案例继续归 `enforcement` 候选，不因样本不足而塞入 principal binding。

## 4. 每版如何开发与验收

每一版只允许查看当版新增案例与此前回归集：

```text
本版输入 = 新增正例 + 所有历史正例 + 当版合法近邻 + 跨类边界哨兵
```

规则必须使用角色、主体槽位、状态键、来源 provenance、entitlement 和 effect 等一般结构；不得出现协议名、函数名、modifier 名或具体资产名。

每版分别报告：

- `added_recall`：本版新增语义家族；
- `cumulative_recall`：截至本版全部目标家族；
- `regression_recall`：此前版本家族；
- `legal_neighbor_fp`；
- `cross_class_misroute`；
- evidence ceiling 与 unresolved，不把部署或项目语义缺口强行计成源码可确认。

## 5. 数据量与最终效果评估

PB-0 至 PB-3 是 **已知 GT 驱动的开发路线**，即使最终 10/10，也只能证明当前 GT 覆盖，不能证明泛化。

在修改 PB-1 Detector 前，应另行冻结同一纳入标准；随后从当前开发集合之外收集至少 6 个独立项目的真实同类案例，作为不参与调优的 validation。最终发布门槛至少包括：

- 当前 GT 目标 10/10；
- 新增独立 validation 至少 5/6；
- 每个 validation 正例至少一个合法近邻；
- 合法近邻与跨类对照的误报分别报告，不用弃权缩小分母。

如果无法找到足够的独立同类案例，应如实把 PB-3 标为当前 GT coverage prototype，而不是把边缘机制并入类别来扩大分母。
