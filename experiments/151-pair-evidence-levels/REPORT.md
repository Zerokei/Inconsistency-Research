# 已覆盖与未覆盖 GT 的函数对证据能支持到哪一层

在 registry 235 中，实验 144 从 165 个机制中选出 22 个能借助同项目参照解释局部修复的候选，其中 12 个当时已有 Detector 覆盖，10 个未覆盖。这里保留这 22 个机制和原 A/B，按同一尺度分别审视配对依据、权限内容与适用范围。原全库另有 29 项只有条件性修复参照、114 项未建立合格参照，本次未给这 143 项分层。[冻结选样](../144-paired-function-authorization-scope/REPORT.md) · [原函数对的逐项源码链接](../../misc/planning/paired-function-source-witnesses-r235.md)

## 满足率

各行累计。分母按 GT 机制计。一个 GT 有两个目标入口时，两者都须达到该层。第四列合并前按原始机制计数，末列仅把六个在位 owner 改写案例按同一种结构计一次。

| 至少满足的条件 | 已覆盖 | 未覆盖 | 22 个候选合计 | 六项 owner 合为一组 |
|---|---:|---:|---:|---:|
| ① 比较权限前，已能用具体状态、共同操作或重复实现指认这对函数 | 11/12 | 8/10 | 19/22（86.4%） | 14/17（82.4%） |
| ② B 提供可对应到 A 主体及对象的授权规则，允许解释角色、数据来源与例外 | 10/12 | 6/10 | 16/22（72.7%） | 11/17（64.7%） |
| ③ B 有显式谓词，A 可以对同一角色或对象使用原检查，操作阶段的政策仍可待证 | 9/12 | 3/10 | 12/22（54.5%） | 7/17（41.2%） |
| ④ 源码还支持在 A 的实际操作阶段沿用该检查，并解释合法用法 | 8/12 | 1/10 | 9/22（40.9%） | 4/17（23.5%） |

④ 允许沿源码查明部署时角色是否已有值、正常初始化实际调用哪个 setter，以及带款变体还有哪些独立约束。③ 与④的分界在于是否还要另行假定治理对首设、停用后清退或借还两个方向的政策。分层反映研究者在给定函数对后所作的判断。

## 每项只列一次，按最高满足层归组

| 最高层 | 已覆盖 | 未覆盖 | 判断依据 |
|---|---|---|---|
| ④ | #38、#48、#54、#61、#73、#111 | — | A、B 都在运行期改写已存在的 owner。B 在写入前查现任 owner，A 可保留原有参数限制并沿用这一检查。#38 是移交与放弃，其余五项有构造式命名或额外写入，逐例核过 owner 的原有来源。[六对的源码锚点](../../misc/planning/paired-function-source-witnesses-r235.md#16-项能指向同一实例中的具体状态) |
| ④ | #101 Maia、#112 NFTX | #89 INIT | Maia 的普通与带款批量调用代表同一虚拟账户，B 认可账户用户或获准 router。NFTX 的两个入口写同五个费率，正常初始化用 A 的同组默认数值直接调用受保护的 B，A 的零值条件也允许治理费率已被设为零的情形。INIT 的更新与撤单均已查出同一类活动订单与调用者仓位，B 对它们作等值检查。[Maia](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) · [NFTX](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3349) · [INIT](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) |
| ③ | #140 Vader | #97 Maia、#171 yAxis | Vader 的 DAO 在构造时已存在，维护两个同名配置的入口均有 `onlyDAO`。A 专做一次性首设，同时写入其他依赖，仍需判定首设者与维护者的关系。Maia 的当前 token 准入由债务归还映射到新增借出。yAxis 的 vault 准入由重排映射到新增和移除；停用后是否允许清退会影响移除的判断。[Vader](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3521) · [Maia](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1262) · [yAxis](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L215) |
| ② | #66 Astrid | #82 Ethena、#94 Lens M-08、#129 TraitForge | Astrid 的 B 从登记表取出凭证，A 须把反向传入的凭证与登记值作比较。Ethena 的转账限制有销毁例外；Lens 要把 Guardian 的查询主体由调用者换成持有人；TraitForge 的批准表达式相同，B 的前提保证调用者是 owner。这些都能点明权限及对象，修正需要改写谓词、受检主体或生效条件。[Astrid](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3633) · [后三项的 A/B 依据](../../misc/planning/paired-function-source-witnesses-r235.md#十个未覆盖候选的权限约束对照) |
| ① | #8 Connext | #85 Gondi、#92 Lens M-03 | Connext 的 B 约束协议内账本扣谁的余额，A 需要确定外部 ERC-20 的实际付款钱包。原生币分支和代存职责能补强修复，B 单独没有执行这项钱包付款规则。Gondi 从新要约 lender 换到旧分段 lender，后者的权利由接口约定给出。Lens 的拉黑与主动取消关注共享状态更新，放宽 A 所需的授权依据要追到 Hub 和专项许可。[Connext](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1522) · [Gondi](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L3762) · [Lens](../../datasets/test_cases/lens-m3/buggy/LensHub.cdef6ebc.sol#L368) |
| 低于① | #79 Decent | #20 AISPACE、#21 AurumNodePool | 原 B 的治理权限有参考意义，但 A、B 配置不同对象，属于同一协议或同一参数管理惯例不足以在小预算内指认这对函数。[三项对照](../../misc/planning/paired-function-source-witnesses-r235.md#3-项缺乏足以选中原参照的证据) |

## 重复结构与可外推范围

12 个已覆盖机制贡献了 8 个④级实例，其中 6 个共享“改写既有 owner”的结构。六项折为一组时，严格层还剩四种观察：运行期所有权修改、虚拟账户普通/带款调用、工厂费率默认/自定义写入、订单更新/取消。合并旨在检验样本构成的影响，没有对项目作源码克隆认定或独立性假设。

从全库层面看，实验 144 的宽口径候选发生率为 22/165（13.3%），分组为 12/104 和 10/61。本表只给这 22 项内部的条件满足率。既有覆盖提供了开发正例；按当时余集看，③级有 3 个、④级有 1 个。它们尚未由本 Detector 检出。平均每合约 1–2 对预算下的检索效果、误报和跨项目效果都须用独立的源码检索实验估计。

从仓库根目录运行 `uv run --offline python experiments/151-pair-evidence-levels/verify.py` 可只读核对上游登记与源码哈希、最终入选身份和两组分母，并从[逐项等级与合并规则](manifest.json)复算表中各行。此检查验证数据与计数，不验证人工语义裁决。
