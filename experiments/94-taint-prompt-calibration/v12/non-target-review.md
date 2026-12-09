# v12 的十七项未登记报警

下表按入口计数。将答复中的决定性说法与冻结源码和实验 91 已有的人工复核对照，供改进审题使用。没有将这些项纳入正式合法对照、修改 GT 或重算 Precision。[参数与源码引用](full-scores.json) · [先前复核](../../91-full-entry-parameter-taint/alert-review.md)

| 入口 | 数量 | 现有证据支持的区别 |
|---|---:|---|
| Visor withdraw；Quixotic setRoyalty | 2 | Visor 第 1653–1654 行用 from 的同意处置 from 持有的份额；关键区别是任何实际取得的资金仍要对应销毁的已有份额。Quixotic 第 1753–1759 行限制费率，要求调用者是所选收藏合约报告的 owner，写回的 royalty 以该收藏为键。答复均未说明自报身份何以赋予对另一个对象的代表权。 |
| Centrifuge requestDeposit、requestRedeem；Pickle yearn | 3 | 前两项由已登记 ward 进入，另有池注册和用户资格约束；当前代码需要区分“获任命者本就可作此决定”和“必须独立绑定到每一池”。yearn 限治理或 strategist；策略决定 want，后面的 earn 按映射路由。任命职责的具体范围会影响裁决，不能仅因没有第二次验证就报错。 |
| Anyswap 两个 ExactTokens…WithPermit 入口 | 2 | 其余两处源码也把获准支出的底层资产转给调用者选择的起始合约，与 057 有具体相似性。属于不同入口，不能为了提高严格 Precision 教模型排除。 |
| Vader repay、harvest、sync、addLiquidity、mintSynth、swap | 6 | repay 的债务和担保取决于既有 member、collateral、debt 组合；harvest 需要核对成员权重、时间键与其消费者；sync 是两个键和账目的绑定，已有范围外会计问题裁决；addLiquidity 需区分开放建池与真正受限资格。后两项共用自选 base 与既有池储备的相关机制，是否属本家族不能按入口数直接认定。 |
| BabySwap 两个出口 | 2 | 报警依赖手续费分支和池映射，不能作为已登记计奖根因的命中。应分别核对转账属于谁及另一项收费关系实际是否受限。 |
| Chainge swap | 1 | 答复已区分被选择的代币与获得额度的另一个 target。额度授予本身并未证明待审参数 tokenAddr 是受信的执行者。 |
| Behodler setDAO | 1 | 选择/覆盖 DAO 的能力受未配置窗口影响，需要区分首次配置和当前家族的外部事实认证。实际窗口及部署状态不能由本次模型输出证明。 |

合计 17 项。两项相邻的 Anyswap 即使具有相同实质也继续按原 GT 入口评分。其余 15 项的全部或部分存在家族边界、业务意图、可达状态或资产归属问题；本次仅复核了报警理由，不能据此给出真实世界误报率。
