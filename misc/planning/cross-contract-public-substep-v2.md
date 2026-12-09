# Detector ② 跨合约扩展 v2 · 下游操作的来源授权

B 接受一项操作时，什么能证明它来自有权发起该操作的组件，或具备与正常上游流程等价的业务凭据？本版收紧了[公开子步骤 v1](cross-contract-public-substep-v1.md)的范围。下列规约可用于逐边复核，实现和自动提取结果见[实验 116](../../experiments/116-cross-contract-source-authorization/README.md)，端到端语义效果待测。

## 判定规则

审计单位是同一配置下的接收实例 B、公开入口 g 和具体效果 E。x 表示本次操作的主体、资源及金额等关键字段。P(x) 是提交 E(x) 所需的业务事实，例如对应本金已到账、对应贷款已经完成拍卖。P 可包含 g 返回后同笔完成的动作。三项证据均成立才确认。

1. **生产调用。** 生产路径经 A.f 调用同一 B.g，并提交 E(x)。定位调用点、接收实例的绑定及最终效果。
2. **来源职责。** 从配置、部署、账本含义、认证链或配套操作中，独立于“有 A 调用 B”建立授权依据。明确谁有权为本次操作提供 P(x)，正常流程如何落实它，B 接受哪些等价凭据。仅观察到一个调用方无法推出它拥有独占权。
3. **准入差异。** 相同配置下，独立进入 B.g 的调用者能在没有相应资格或等价凭据时提交 E(x)，且 P(x) 不成立。检查 modifier、内部函数、下游验证及整笔回滚。输出必要配置条件；缺失的实例绑定、业务职责或效果证据影响结论时，标记待证。

最后做修复反事实。单一来源时，核对按实例限制为 A 是否能消除该缺陷并保留合法路径；多来源时，核对获准角色集合，或 B 独立核验的消息、付款或结算记录是否绑定同一 x。若 S 内的组件仍会转发同一无效请求，限制来源本身不充分。若用户有权直调，合法操作仅需独立的资产或数值校验，将其归入对应审计问题。

## 候选与裁决流程

| 阶段 | 规则 |
|---|---|
| 结构筛选 | 从同版本生产源码枚举跨合约外调，匹配可独立进入的 public/external 接收函数。依据类型、继承、创建或配置赋值解析接收者；代理保留存储实例与实现。支持构造函数、内部辅助函数及能还原 selector 的低层调用。按接收入口汇集多个父调用。未解析边单列待补。 |
| 证据组装 | 从 g 向下展开至记账、资产操作、权限配置、实例创建或可信通知；向上补齐认证、参数来源及外调返回后的配套动作。收集其他合法调用者、可替代凭据、配置读写及源码位置。已有 modifier、缺少名为 A 的状态变量、g 自身只转发，都应保留候选。 |
| 语义复核 | 每个接收入口一次送审，可按效果分别裁决。输入仅含源码与可溯源的中性配置。使用[独立审查提示词](cross-contract-public-substep-v2.prompt.txt)。GT、下表、原报告、修复版及历史裁决只进入评估端。 |
| 输出 | 给出生产边、接收实例、业务对象及效果、来源职责及依据、已有检查、独立调用的差异、修复对合法路径的影响、源码位置与适用条件。裁决为“确认／排除本模式／证据不足”。 |

## 11 项开发验收

每行须匹配接收入口与具体根因。数据采用实验 115 的 registry 235，源码 SHA-256 和 GT 身份沿用[冻结清单](../../experiments/115-cross-contract-public-substep-scope/manifest.json)与[逐项裁决](../../experiments/115-cross-contract-public-substep-scope/review.json)。

| GT | 生产边或路径 | 命中须解释的业务事实 |
|---|---|---|
| [13 · GYM](cross-contract-public-substep-source-review.md#edge-13) | Bank → SinglePool.depositFromOtherContract | Bank 已向同一池交付对应受益人的净本金，池才据此入账；代币额度不能证明到账。 |
| [31 · GFA](cross-contract-public-substep-source-review.md#edge-31) | 主币._toPawn → Reward.setReward | 奖励记录须对应同一用户已扣额度及已划转本金。 |
| [32 · GFA](cross-contract-public-substep-source-review.md#edge-32) | 主币.constructor → Reward.init | 主币创建并配置该 Reward；既有奖励使用的释放比例可在运行期被独立改写。 |
| [33 · GFA](cross-contract-public-substep-source-review.md#edge-33) | 主币._mineCoin → Reward.generateReward | 本轮生成须经主币的周期、库存检查，且价格取自指定交易对。 |
| [34 · GFA](cross-contract-public-substep-source-review.md#edge-34) | 主币._transfer → Reward.releaseCoin | 清除受益人待领额应属于同一笔领取与付款，付款在外调返回后处理；另行区分库存不足的兑付差额。 |
| [80 · Decent M-02](cross-contract-public-substep-source-review.md#edge-80) | UTB → Adapter.bridge → Router.bridgeWithPayload | 启用收费时，带载荷桥接须结清该笔协议费；桥传输成本与此项费用分别核对。 |
| [115 · PoolTogether](cross-contract-public-substep-source-review.md#edge-115) | DirectRelayer.relay → Auction.rngComplete | 还原编码的 selector，核对预期接收实例及其配置中继；开奖与结算数据须来自真实拍卖。公众可以触发上游。 |
| [133 · Vader H-14](cross-contract-public-substep-source-review.md#edge-133) | Router._handleTransferIn → Pools.lockUnits | 扣减成员份额、记给直接调用者，应绑定 Router 的抵押托管与借贷记账。该结论不推定上游已验证成员同意。 |
| [172 · Yield](cross-contract-public-substep-source-review.md#edge-172) | Wand.addAsset → JoinFactory.createJoin | 同一工厂为该资产保留的确定地址应服务于获准接入，创建后还须授权与登记；影响限于后续接入受阻。 |
| [81 · Decent M-03](cross-contract-public-substep-source-review.md#edge-81) | Adapter.receiveFromBridge → UTB.receiveFromBridge | Adapter 认证桥执行器，UTB 受理桥后指令时缺少同等来源认证。保留多适配器配置和合法本地请求路径。 |
| [83 · Gondi H-03](cross-contract-public-substep-source-review.md#edge-83) | Liquidator.settleAuction → Distributor.distribute → LoanManager | 通知中的贷款、分层及回款应来自真实拍卖结算。已登记的管理器身份无法证明通知真实；核算影响依赖管理器接受该通知。 |

## 合法对照与计分

- GYM 修复版在同一入口挂上有效的 onlyBank，预期排除该 GT。Yield 修复版仍允许公开创建，但普通 CREATE 不再消耗按资产预留的确定地址，也应排除该 GT。[GYM 修复](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/fixed/contracts/GymSinglePool.sol#L286) · [Yield 修复](../../datasets/test_cases/yield-m7/fixed/contracts/JoinFactory.sol#L14)
- Vader 的 swap 明确允许直接兑换，mintSynth 有合法 Vault 调用。这两个入口的基币校验问题不能误报为缺少 onlyRouter。上述对照只评价特定归因。第 84 项角色子集和第 86 项鉴权条件错误另列诊断。[合法调用对照](cross-contract-public-substep-source-review.md#edge-vader-h14-h-13)
- 分开记录找到生产边、送齐证据和最终按根因确认的项数。开发集召回分母固定为 11；未进候选、截断及待证保留在分母中。完整候选集与按项目留出的独立样本分别统计候选量、TP、Other_TP、FP、FN、待核与 Precision。GFA 四项、同项目的补充源码及重复快照同组。多条边解释同一缺陷时只记一个 GT。
- 七家族既有并集只覆盖 #32（① Other_TP）。若 11 项均经实测确认，最多新增 10 个开发 GT。11 项均为设计已知样本。
