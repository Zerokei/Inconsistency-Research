# 343 · 从实际领取用途识别账户字段

Scanner 1.0.0.dev10 在 7 份登记源码配置上重编译并求解。本面板共命中 11 个 GT，保留原有 9 个，新增 Centrifuge #7 和 Munchables #110。#7 的两个外层入口对应同一个根因。#110 位于 57 个开发根因之外。清单为 registry_version 412、修订 2。[清单与指纹](manifest.json) · [GT 计分](score-v2.json) · [逐项扫描结果](results.json)

## 字段怎样进入图

对同一生产宿主，E1 收集在一次成功结算中对同一账户发生的扣减与付款。编译器给出存储声明、字段和各层索引，收款人绑定到其中唯一的地址坐标。共用入口参数或已解析的内部返回值时可以按同一数据流静态建立联系。孤立的相等字面量不能建立联系。额度发生换算且存在该字段的上界检查时，二分类 Decider 只读写入、约束及付款三个片段。只有肯定回执可以提供这项用途证据。没有观测到领取用途的账本仍沿用既有启发式。

提现路径上的时钟比较单独处理。编译器必须能把比较中的读绑定到领取记录的另一个确切字段，且成功兑付要求通过该比较。写这个字段时，图表达已有正权益的同一账户以及可能被推迟到未来的行权时间。普通记时、清零、写成当前时间和本人设置分别有源码对照。计算只覆盖实现支持的表达式，无法据此证明任意资产折算或时钟运算。字段扣减是对账户的操作。消费、调用资格和原调用者选择账户的授权在图中各有作用域。[字段取证](../../Scanner/scanner/authorization/field_use.py) · [定向用例](../../Scanner/tests/test_field_use.py)

## 两个真实根因

| 案例与输入 | 重新编译后的证据 | 计分 |
|---|---|---|
| #7，移除实例配对的对照 | 在 InvestmentManager 两个结算入口找到四项扣减决定，分别来自同一额度的清零和减记两条分支。池的 manager 可以通过 file 更换，外层 deposit、mint 各有 0 项传入的扣减决定。 | 外层对照 0/2 报警 |
| #7，加普通配置 | 两个外层入口均将第二个实参 receiver 传到下游账户索引。实际份额交付和 maxMint 减记绑定于同一账户。两张图的选择者均为 U，对象均为 A1。下游对池的调用资格只进入内层成功路径。 | 命中，计 1 个 GT |
| #7，同配置下仅给两个外层入口增加 receiver == msg.sender | 两次下游扣减均可发生，两张图均判无风险。 | 修复对照 0/2 报警 |
| #110，只给登记的生产源码 | lockOnBehalf 更新的 unlockTime 与 unlock 中阻止提款的字段一致，落在同一用户、同一币种的记录。相邻 lastLockTime 写入没有产生行权决定。 | 命中，计 1 个 GT |
| #110，仅移植已核实官方版本的入口 modifier | 保留原审计版依赖和函数体。路径包含 caller 等于配置表对固定角色键的查询结果，但生成的授权依据没有把这个外部查询结果绑定为获准代设期限的角色。该入口仍报行权风险。 | 1 个已定位的对照 FP；未扫描整个官方修复提交 |

普通部署条件来自部署脚本设定 manager、PoolManager 将其传给工厂并给池授权、工厂调用池构造函数，以及正常测试的建池路径，适用于该配置阶段。实例输入只给 manager 的指向，账户位置、内层消费与外层实参来自 Scanner。报告保存实例条件。固定提交的 modifier 按文件指纹与原始头部差异核验。[建池测试](../334-relayed-account-settlement/evidence/TestSetup.t.sol) · [部署设置](../334-relayed-account-settlement/evidence/Deployer.sol) · [#110 官方对照来源](../../datasets/test_cases/munchables-h1/description/assets/fixed-version.json)

## 回归与局限

- 7 份原始配置共有 289 → 294 行风险报警。Centrifuge 的 4 行位于内部结算入口，Munchables 贡献 1 行。其余 5 份配置的报警位置和条数均保留。报警行与去重 GT 分开计数。
- 保留的 9 个旧根因为 #13、#31、#34、#133、#142、#143、#168 及 Vader 的 M-17、AC-BURNSYNTH-OUTPUT-ASSET-01。按原入口、操作、对象和实际报告行对齐，并重新求解冻结图。
- 对常规字段名及去除业务含义的等价改名分别测试权益扣减、同记录旁路计数、提现期限、本人的操作、强制同一账户、固定数值巧合、互斥分支及不同常量子键。另测写入当前时钟、过去时刻和清零。可兑现权益和某些按支付量递减的业务配额可能具有相同的局部数据流，面板不足以证明二者总可分辨。
- 预算为 0 次在线模型调用，旧回执复用。GymVaultsBank.withdraw 的 1 项新消费分类缺回执，E1 标记该处未完成。#7 和 #110 的字段用途由静态证据建立。缺回执、类型 IR 超出原有界限及未覆盖资金模型都不能充当干净负例。
- 本轮没有重跑 100 份配置。最近一次全量实测仍是实验 340 的 45/123。本次 11 个命中的统计范围为实验 343 面板。[全量基线](../340-claim-funded-payout/REPORT.md)

## 复算

第一条命令只读核验冻结产物及原有 GT 的图。第二条运行小型正反对照。第三条按配置重新编译 7 份原始输入及 3 个条件或修复对照。重新冻结使用 evaluate.py 的 --freeze 参数和独立目录，新旧实现指纹都要匹配。

```sh
uv run --offline python experiments/343-account-field-use/evaluate.py
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_field_use.py
uv run --offline python experiments/343-account-field-use/run.py /tmp/scanner-field-use
```

恢复 dev9 时，在独立副本中将 original 的四份文件还原至 Scanner/scanner/authorization，并移出新增的 field_use.py、use_guards.cjs、field_transport.py。重算的实现指纹应等于 manifest.baseline_implementation。[归档指纹](artifacts.json)
