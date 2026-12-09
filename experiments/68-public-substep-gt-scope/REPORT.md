# 实验 68　公开非只读子步骤在全部在研 GT 中的覆盖范围

registry 203 的 120 个在研机制、124 条登记 finding 全部进入分母。**8 个机制有同一声明内、可由父路径直接说明的公开子步骤风险，占 8/120（6.7%）。实验 67 冻结的 68 个候选实际带出其中 7 个，占 7/120（5.8%）。** 差额是 Spartan 124，源码里有完整父子关系，实验 67 选入的合约声明却不含 SynthVault。另有 Malt 103 需要检查后续解除质押对状态的使用，本报告单列。33 个首次配置机制沿用原单列范围。[输入与版本](manifest.json) · [120 个机制的逐案矩阵](matrix.json)

## 冻结候选与源码范围

| 证据口径 | 去重机制 | 登记 finding | 包含内容 |
|---|---:|---:|---|
| 冻结候选定位到登记的漏洞子函数 | 11/120 | 11/124 | 同一源码版本及函数声明，已实际选中 S |
| 其中，父子关系直接解释登记根因 | 7/120 | 7/124 | 012、016、018、053、076、078、120 |
| 其中，需另查消费该状态的路径 | 1/120 | 1/124 | 103 Malt |
| 其中，只定位到函数 | 3/120 | 3/124 | 090 JPEG’d、109 MIMO、121 Rubicon |
| 另外，源码中可直接确认为同一模式 | 1/120 | 1/124 | 124 Spartan，选材漏掉目标声明 |

只看实验 67 的 44 个目标声明候选能直接解释 5 项；加入基类实现后，68 个候选多带出 ALP 和 The Sandbox，合计 7 项。旧手工子步骤类中的直接匹配仍是 3 项。此次全表核对在冻结候选中另外找到 4 项，均有独立的代码依据。以项目的其他函数也被选中、入口同名、同一 GT 的其他位置被选中等理由均不增加计数。此处衡量候选附带的证据；没有运行 Taint，没有测得端到端召回率或精确率。

## 直接解释根因的 8 项

| GT | 父入口 P → 公开子步骤 S | 父路径对本次操作多落实了什么 | 实验 67 |
|---|---|---|---|
| 012 LeetSwap V-1 | swap → _transferFeesSupportingTaxTokens | 把划款币种和金额绑定到本次成交与计费规则。 | 选中 · [源码](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L593) |
| 016 ShadowFi V-1 | triggerBuyback → burn | 父入口将扣款账户固定为调用者。独立入口能指定他人作为被扣款人，未核验其授权。 | 选中 · [源码](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L814) |
| 018 ALP / StableCoinVault V-1 | deposit、redeem 等 → _swap | 兑换由正在执行的存款或赎回流程触发，直接调用可以独立决定兑换操作。两端在基类 BasePortfolioV2。 | 选中 · [源码](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4189) |
| 053 The Sandbox / Land V-1 | burn、burnFrom → _burn | 外层按 tokenId 查询真实持有人，绑定本人或获准的操作人。子步骤接受外部给出的账户。两端在 ERC721BaseToken。 | 选中 · [源码](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524) |
| 076 Reaper Farm V-1 | redeemAll → redeem | 外层将份额所有者和接收者绑定为 caller；改由他人发起的赎回缺少相应份额授权。登记机制包括 withdraw 和 redeem，复核确认其中的 redeem 路径。 | 选中 · [源码](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2447) |
| 078 Phoenix Finance V-1 | buyLeverage 等 → delegateCallSwap | 父流程在业务操作中构造兑换指令；子入口允许外部独立给出指令。这里只确认已登记的调用边界，库部署及实际经济结果不在本次复核范围。 | 选中 · [源码](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/buggy/MainContractFlattened.sol#L1201) |
| 120 Revert Lend H-04 | executeWithPermit → execute | 父入口核验请求者是这枚 NFT 的 owner；工具已有操作权限时，直接执行入口没有将本次指令绑定给 owner。 | 选中 · [源码](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3545) |
| 124 Spartan · 第三方重锁 | SynthVault.deposit → depositForMember | 父入口固定为本人仓位；直接代存还会重写指定成员既有仓位的解锁时间。这项效果超出代付新资金本身。 | 源码补查；冻结目标只有 Dao · [源码](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2490) |

## 为什么有的入口不计入直接覆盖

- **103 Malt M-05。** bond 固定 account 为 caller；bondToAccount 按 caller 写入同块标记，却给指定 account 记仓位。代付本身有合法用途。还需读 unbond 及 _unbond，才能确认需要保护的是受益仓位的同块退出。若允许 Taint 调取这段消费路径，冻结候选有 **8 项可跟进**，加上补查的 Spartan 合计 **9 项**。[父子入口](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1708) · [解除质押](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1847)
- **090 JPEG’d、109 MIMO、121 Rubicon。** JPEG’d 的 depositAll 与独立 deposit 都经过同一个有缺陷的身份判定。MIMO 被带出的是同厂的 deploy 包装入口，登记要求的校验与登记在 Registry。Rubicon 的 make 原样转调有问题的四参数 offer，父入口同样缺少所需限制；与它有意义的撮合对照是另一条业务路径。三项都精确选中了漏洞函数，但仅看被带出的父子关系，不能据此解释该 GT。[JPEG’d](../../datasets/test_cases/jpegd-m9/buggy/YVault.sol#L1076) · [MIMO](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyFactory.sol#L861) · [Rubicon](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1218)
- **087 Holograph M-01。** 补查源码能找到 safeTransferFrom 的公开重载；短重载只提供空数据，并未建立下游 hook 所需的可信原始主体。它同时处于实验 67 的选材之外，没有增加任一口径的覆盖。[重载与调用](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L12642)
- **同一实例不等于同一声明。** BancorNetwork 055 的业务入口调用继承自 TokenHandler 的公开 helper；LEVUSDC 046 的业务 ABI 入口与 CurveSwap 的公开 helper 同样跨继承声明。将这些调用纳入属于更宽的静态范围，每项目 0.82 个候选的统计不适用于该范围。[Bancor 子函数](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L537) · [LEVUSDC 子函数](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L2683)

## 核对方法与证据上限

1. 沿用实验 67 的 registry 203 压缩快照、在研登记身份、目标声明和编译器版本，按实验 62 稳定编号归并跨目录投影。每个 GT 保留单独的登记引用。没有重新调整任何历史候选、GT 或分类。
2. 回放冻结的 95 个活跃源码单元并核对 SHA-256。按同声明调用关系、非只读公开 P 与 S、不同声明 ID 和函数文本去重，复得 44/68 个候选。对登记的源码哈希、实现区间和函数名取交集，重载用具体实现位置区分；处理登记起点落在函数前注释的情况。逐案检查登记根因、参照路径和关联位置，不能把同名重载、被调用的 internal、父路径或下游影响冒充漏洞子函数。
3. 用完整登记源码补查选材遗漏。涉及 153 份不同源码，111 份可拿到并校验编译 AST，其中 16 份只用于补查。其他 42 份未在本次得到独立编译 AST，按登记材料和相关代码检查，保留不确定性。120 个机制中，106 个至少有一份登记源码进入实验 67，14 个没有。因而 **8 是全库已经确认的直接适用数，不是证明剩余代码绝无其他表达的上界**。
4. 矩阵保存了所有 120 项的判定、124 项登记 finding 的源码覆盖和交集，以及正例和争议项的父子位置。首次设置按约定移出分母。跨合约机制保留在 120 项分母中，计入直接覆盖仍需找到同一合约声明内能解释根因的父子路径。[逐项判定依据](adjudications.json)

仓库根目录运行下列命令可离线重新编译、校验源码与冻结结果。已有相同哈希的 AST 时可重复指定 `--ast-dir`。默认只读验证，`--output` 用于输出独立的复算文件。

```sh
uv run --offline python experiments/68-public-substep-gt-scope/audit.py
```
