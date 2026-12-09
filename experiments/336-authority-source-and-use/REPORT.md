# 实验 336 · 从角色登记追到实际操作

目标是检验同一条授权图规则能否覆盖三个已知缺口。评估沿用实验 335 的 registry_version 412 修订 2、57 个直接可表达根因和 68 份扫描配置。根因标签仅用于扫描后的计分。[清单](manifest.json) · [逐根因与源码证据](results.json)

| 根因 | Scanner 从源码恢复的关系 | 计分 |
|---|---|---|
| #43 SafeMoon | 管理员可以为地址登记收费档位。普通转账路径则接受 caller 所指合约的响应，随后用新登记的档位查费用配置，并实际更新该配置选中的收款账户。登记在第 791 行，消费在第 1615 行。两个转账入口按一个根因计。 | 纯源码严格命中 |
| #86 Gro | 受管理员控制的登记为适配器分配非零索引。用未登记 caller 的默认值 0 代入实际守卫，原 solc 0.6.12 下无符号减一发生回绕，换算后的输入可以到达 Controller 第 376 行发给配置 PnL 的记账指令。收益和亏损两条路径按一个根因计。 | 纯源码严格命中 |
| #6 BendDAO | 同一记录登记出价人和出价金额。赎回路径依这两个字段退款。清算路径累计该笔出价、检查是否足以结算、删除记录，却把对应 NFT 交给代理传入的 caller。单元素输入使两个循环的成功下标都对应同一 NFT。 | 纯源码严格命中 |

**按源码检出同一根因计，覆盖为 45/57。** 实验 335 的 42 项全部保留，本轮三个开发目标各计一项。计分修订 2 复用了同一批 68 份扫描结果，重新核验了旧决定、新增决定和合法对照。此次新增计入的 #6 在原扫描中已经报警。扫描输入、图、风险位和模型回执均沿用原归档。[运行归档](runs.json.gz) · [原计分版本快照](scoring-v1.tar.gz)

主指标要求默认 Scanner 的纯源码运行在登记配置下取得宿主字节码，并在相应入口的可行路径上，对 GT 指定的操作、对象和授权缺口报出风险。同一根因按稳定 ID 去重。实际部署是否启用该实现另作证据备注。对 #6，原版 NFT 转出分支的图可行且有风险，真实修复版同一交付点的图可行且受权；代理在历史部署时指向哪个实现仍未核实。本次见证限于 NFT 转出分支。[原版交付](../../datasets/test_cases/benddao-h7/buggy/IsolateLogic.sol#L6321) · [修复版交付](../../datasets/test_cases/benddao-h7/fixed/IsolateLogic.sol#L491) · [修复版图](controls.json)

## 剩余 12 个根因

下表的“决定 / 风险”来自本版纯源码归档，只统计各 GT 登记的入口和构建配置。其中的风险可以属于同一入口的其他操作。先前实验的不同输入、独立原型和改配编译按各自条件注明。表中研发优先级是依据这些证据作出的判断。[逐入口读数](results.json) · [原始根因要求](../313-role-graph-project-solve/MATRIX.md)

| GT | 决定 / 风险 | 现有证据与下一步 |
|---|---:|---|
| Vader · LP 抵押授权 | 14 / 11 | **优先整合。** 实验 329 在普通测试配置下已把外层成员、下游 LP 扣减和同成员抵押记账连成一张图，本人借款对照受权。默认入口现有报警针对其他决定。把这段跨调用抽取接回默认管线，保留实现选择的来源，并用纯源码输入验证它能否生成同一见证。[实验 329](../329-cross-frame-account-decision/REPORT.md) |
| #7 Centrifuge | 0 / 0 | **优先验证账户消费。** 两个入口都已编译。需要证明外层选定的 receiver 就是管理器中被扣减已结算领取额度的 user，并把池的调用权限与用户的授权分开。实验 334 已有部署配方及抽取原型，冻结进度为 0/2 个项目。[334 清单](../334-relayed-account-settlement/manifest.json) · [进度](../334-relayed-account-settlement/checkpoint.json) |
| #123 Spartan | 0 / 0 | **与 #7 共用一次实验。** DAO 代成员领取，收款人仍是成员，但已有份额随之减少。要在相应金库实现上连起同一成员和扣减，测试“本人请求”和“外层替他人决定”两条对照。334 尚无该项目的冻结求解结果。[334 清单](../334-relayed-account-settlement/manifest.json) · [案例对照](../312-role-graph-coverage/MATRIX.md) |
| #83 Gondi | 0 / 0 | **适合独立小实验。** 源码已给出从分层贷款记录到管理器清算通知的参数流。管理器受登记、调用者支付本金都不足以证明这笔贷款的清算已经授权。可先验证能否抽取“通知对应哪一笔已确认的贷款”，并用已认证的同类通知作合法对照。[通知使用点](../../datasets/test_cases/gondi-h3/buggy/LiquidationDistributor.sol#L1856) |
| #101 Maia | 2 / 2 | **先处理构建。** 目标指令已有同根因图。登记配置因 Yul 栈深错误未产出宿主字节码；同源码、同编译器开启优化后的历史对照已命中。应先核对审计时的构建配置，再决定能否纳入主指标。[实验 313](../313-role-graph-project-solve/REPORT.md) |
| #25 BabySwap | 35 / 11 | **已有额外输入下的命中。** 提供历史实例快照时已有计奖市场的同根因决定。纯源码运行的 11 笔风险均属其他决定。可验证能否仅由源码产生带有明确实例前提的计奖决定；如果只能由快照产生，继续列在实例证据层。[纯源码与实例对照](../324-scanner-authorization-graph/REPORT.md) |
| #115 PoolTogether | 0 / 0 | 普通集成配置能确定预期 relayer。下一步是把实际消息来源和开奖参数绑定到具有结算权限的操作；已有配对扫描表明，只补 relayer 身份仍没有决定。[实验 328](../328-instance-evidence-ablation/REPORT.md) |
| #173 Yield | 4 / 3 | 本地场景有工厂及有序资产对对应的池。仍需将批处理选中的指令、调用者控制的数据和该池实际使用的持有人 LP 额度连到同一决定。旧版下游复测也未确认这项额度关系。[配对扫描](../328-instance-evidence-ablation/REPORT.md) · [额度复核](../302-downstream-context-retest/REPORT.md) |
| #81 Decent | 3 / 1 | 已报的是 spender。需要把桥接回调的来源、传下去的指令与执行器实际操作关联，并与正常收费或签名入口区分。[跨合约证据盘点](../328-instance-evidence-ablation/REPORT.md) |
| #99 Maia | 2 / 2 | 已有 spender 与发行报警。还需把池 ID 查询、实际由 Router 出资、外层用户取得 LP 及本笔出资依据放到同一条成功路径上。[跨合约证据盘点](../328-instance-evidence-ablation/REPORT.md) |
| #44 P404Token | 6 / 4 | 两份配置的四笔风险都是余额增记。还需关联底层 NFT 的所有者、实际处置条件和包装权益接收人，特别要保留底层实现施加的业务约束。[原根因对照](../312-role-graph-coverage/MATRIX.md) · [源码范围](../328-instance-evidence-ablation/REPORT.md) |
| #98 Maia | 2 / 0 | **最后处理。** 两端入口可见，需要把来源链、分支端消息字段、根端接收和最终资产登记连到同一条消息；部分分支端宿主还缺字节码。现有两个决定都未报风险。[根因与构建记录](../325-direct-root-baseline/results.json) |

建议下一轮以 Vader 为已有关联证据的正对照，以 #7 和 #123 检验同一套跨调用账户消费语义能否迁移；#83 单独检验贷款通知的授权对象。#25 和 #101 另走输入证据与构建核验。这些候选均保留在 57 项原分母内。

## 模块职责

- 编译前端按声明身份记录读写、实参、返回值、守卫和求值次序。算术依据编译版本、位宽和受支持的运算模式解释。跨入口只在同一编译宿主汇合证据。[引用与路径](../../Scanner/scanner/authorization/reference.cjs) · [调用数据](../../Scanner/scanner/authorization/calldata.cjs)
- 语义抽取把管理入口写入的资格与使用它的指令或配置关联起来。对于持久记录，分别核对登记、退款、结算及交付的对象。如果实际路径要求收款人与登记角色相等，静态依据直接进入图。[登记资格](../../Scanner/scanner/authorization/registered_roles.py) · [记录交付](../../Scanner/scanner/authorization/record_delivery.py)
- 只有“这项交付是否应归该登记角色”需要补证时，Decider 才接收两条登记语句和交付处的局部源码。问题中没有项目、函数、GT 或类别标签。返回值只表达这项业务关系，地址、记录键、实际调用和作用域分别由静态层建立。三份真实回执对原案、明确允许指定第三人的对照、真实修复片段分别答 yes、no、no。修复片段单独询问时得到的 no 表明局部语义有漏识的可能。修复版中可证明的同记录等式由静态层直接处理。[请求](requests.json) · [二分类接口](../../Scanner/scanner/authorization/decider.py)
- 图上仍只判断实际决定是否有同作用域、同决定位置且同路径生效的授权依据。求解器的文件指纹与 335 完全相同。[求解规则](../../Scanner/scanner/authorization/rule.py)

## 回归与边界

68 次默认扫描逐项对照 4,510 个入口与 4,049 项旧决定。原有决定的图、授权依据、可行性和风险判定逐项一致。本轮新增 7 项决定，5 项判有风险，去重后是上述三个目标的 4 个入口。另按 313 原编译配置重建 51 份目标配置，逐份核验源码、编译器、编译分组与字节码结果。[字节码核验](bytecode.json) · [逐项校验程序](verify.py)

十个定向变体均按原项目配置从源码扫描。三个等价改写保留风险，分别改了登记表名字、比较式的方向、读取地址时的等价位运算。其余七个对照均无新增风险，包含一个真实修复版、四个加强身份约束的变体及两个拆断证据关系的变体。在七个对照中，三个有可行且受覆盖的决定，两个使未登记身份的目标路径不可行，两个拆除证据关系后未生成决定。覆盖率与误报数均只适用于本次清单，尚无独立留出集的精度估计。[逐条判定](controls.json)

真实修复对照使用数据集中已核实的 IsolateLogic.sol，并配上同一上游提交的 Errors.sol，其余依赖和编译设置沿用原项目。固定收款人及其同记录约束可在图上直接验证。[已登记的修复](../../datasets/test_cases/benddao-h7/description/assets/fixed-version.json) · [配套依赖来源](https://raw.githubusercontent.com/BendDAO/bend-v2/79c5e34248949871cae035c573ca256f3178da84/src/libraries/helpers/Errors.sol)

当前可识别的资格登记限于能找到独立受权写入的地址索引。批量记录的严格等价比较只证明了单元素输入。其他代理编码、未知实例、超出当前算术子集的合法路径，以及可由第三方合法转授权的业务仍可能需要更多证据。这三项实验没有证明抽取规则完备。

## 复核

在仓库根目录运行以下命令。常规复核读取冻结的图与缓存，不发送模型请求。第二条从原源码重跑 68 份配置，输出目录须为新目录。

```sh
uv run --offline python experiments/336-authority-source-and-use/verify.py
uv run --offline python experiments/336-authority-source-and-use/replay.py /tmp/authorization-336-replay
uv run --offline python experiments/336-authority-source-and-use/previous.py
```
