# 实验 358 · 谁能影响哪项受保护的决定

默认 Scanner dev17 在构建匿名图前要求每项 D 提供源码证据。对实验 357 指定的三条 FP，按宿主、入口、源码字节区间、效果序号、决定和操作数匹配，三个旧 D 均已停止生成。三个项目的全部报警从 56 条降到 48 条。预选的 10 个独立 GT 均有实际发出的同根因报警。[冻结选择](selection.json) · [逐配置差异与 TP 原图](results.json)

| 项目 | 目标决定与回归结果 | 项目全部报警 |
|---|---|---:|
| Munchables | `unlock` L420 的原生币 `transfer(_quantity)` 只有金额实参，C1 指令 FP 消失。同一行现在有一条 E2 报警，原生币付给 caller，由其身份决定收款账户。L405–416 已按本人仓位检查金额、到期时间并扣账，这条付款报警也是 FP。 | 5 → 5 |
| LiquidXv2Zap | `withdraw` L447 的 `safeTransferFrom(account,address(this),amount)` 在库内 L191 生效，固定目的地的 D 消失。当前报警定位到 caller 指定的付款账户 A0。GT #95 是同项目的 `deposit`，两个入口独立计分。L501 空 calldata 的旧 C1 指令报警也消失，收款人的 E2 报警保留。 | 13 → 12 |
| TrustPad | `claim` L413 将当前累计值写回本人的结算基准。L389 的实际入账式与 L440 的读法都将旧字段用作减项。替入本次新基准后，入账式还原为原有账户余额，L413 不再生成增记 D。 | 38 → 31 |

**按 FP 行复核。** TrustPad L413 在 dev16 有 9 条历史已裁增记误报，本轮去掉其中 5 条，覆盖 `deposit`、`withdraw`、`claim`、`stakePendingRewards`、`upPool`。余下 4 条的账户来自参数或数组元素。另有两条 `claim` 的收款人报警，L319 的费用流向由 `setFees` 的 `onlyOwner` 入口设置，普通 caller 不能独立改选它。两条是同次付费在不同分析路径的报警行。按源码复核三个项目的变化，共去掉 10 条错误决定，即 Munchables 1 条、LiquidXv2Zap 2 条、TrustPad 7 条。其中包括指定的三条。另在 Munchables L420 产生 1 条可确认的付款 FP。LiquidXv2Zap 的来源报警单独列出，`withdraw` 的来源报警没有计作新增 GT；精度分母仍需逐条裁决。[变动报警逐行裁决](review.json) · [旧版六项逐决定复核](../357-decision-and-basis-review/REPORT.md) · [TrustPad 历史目标](../355-checkpoint-holdout/REPORT.md) · [dev16 报警身份](baseline.json)

**生成门槛。** 源码映射记录受保护的操作数、来源实参声明或调用者身份、入口到效果的调用位置。入口触发本身也可以影响已识别的受限操作，例如对固定账户执行一次权益消费；这种 D 明列触发动作。多效果推导还须携带被关联的源码位置。抽取器分别检查代扣来源、收款人、指令字节和执行目标。地址的等宽类型转换保留其来源，内部返回按返回值追溯；当条件在不同分支选出不同值时，记录选择它的条件。在源码中直接被成功条件钉到当前合约或常量的参数，不能凭该参数生成自由选择 D。显式截断的操作数和无法解析的内部返回记入分析状态。求解器继续只读取匿名决定、路径和依据。[影响证据](../../Scanner/scanner/authorization/influence.py) · [决定生成](../../Scanner/scanner/authorization/extract.py) · [投影入口](../../Scanner/scanner/authorization/pipeline.py)

**权益语义的边界。** 收紧 L413 使用的是同账户减项的声明、键、旧公式及本次重新读取的 RHS。新的弱于完整结算证明的证据只用于本人账户的直接增记分类。它不会授权推进他人的基准或证明已经足额付款。原来的结算配对仍独立核对路径和实际入账。回归含 caller 自定基准、跨账户、使用旧快照、真实增记和仅修改付款数量的对照。其他字段仍依赖既有静态账本分类或局部语义回执，源码影响证据本身不能保证这些分类都正确。[基准写入证据](../../Scanner/scanner/claim_checkpoint.py) · [语义反例](../../Scanner/tests/test_claim_checkpoint.py) · [操作数对照](../../Scanner/tests/test_decision_influence.py)

| 同根因 TP 对照 | 当前命中 |
|---|---|
| #18、#23，开放指令字节 | 原指令决定保留 |
| #55，独立可选收款人 | 原收款人决定保留 |
| #31、#72，分别给参数账户和本人产生真实权益 | 原增记决定保留 |
| #4、#8、#95，外部指定被扣款账户，收至当前合约 | 同入口、同效果、同资产改由付款来源 D 命中，核对来源对象等于原实际付款账户 |
| #166，指定付款人与铸造受领人 | 同根因来源决定与既有发行决定均命中 |
| #110，影响他人仓位的可行权时间 | 原行权条件决定保留 |

使用 registry_version 412、修订 2，12 份登记配置均经默认 CLI 重编、构图、求解，逐项核对生产源码和依赖哈希、配置、编译器、已编译文件及回执。10 个 GT 按根因去重，包括 #31 的两个配置。#4、#8、#95 和 #166 的付款来源重定位与登记的业务根因一致。所有请求均使用已有回执。ALP 和 Vader 各有原配置的部分源码编译诊断；三个指定项目没有编译诊断，Munchables、TrustPad 的部分空数组变体仍有分析限制。本实验属于开发专项回归。[评估清单及指纹](manifest.json) · [按根因登记的纳入集](../../datasets/cohorts/overgrant-r412-v2.json)

只读核验运行 `uv run --offline python experiments/358-decision-influence/verify.py`，检查归档哈希、报警差集，并重解归档 TP 图。运行 `uv run --offline python experiments/358-decision-influence/run.py` 可从登记源码和历史回执在临时目录重新编译全部专项配置并逐项比对结果。

交付核验在独立临时目录从头重编 12 份配置，结果与归档逐项一致。共检查 657 项 D 的源码映射，复用 114 项配置内去重回执。Scanner 测试 71 项通过，仓库测试 389 项通过。
