# ⑥-B 业务配置地址写入

registry_version 237。四个开发 GT 对应的公开入口均被⑥-B 筛中，共五个地址字段。在相同四个问题入口上，⑥-A 命中 0/4，⑥-B 命中 4/4，并集命中 4/4。样本是根据这种机制选出的已知正例。独立测试集的 Precision、Recall 和全库新增覆盖仍待评测。[固定清单](manifest.json) · [逐字段输出](results.json)

| 开发 GT | 入口 | 地址被写入后怎样参与业务 |
|---|---|---|
| #9 Curves | FeeSplitter.setCurves | curves 提供 balanceOf 和 totalSupply 使用的外部账本读数，参与算术。 |
| #37 Rikkei | SimplePriceOracle.setOracleData | oracleData 按资产索引，getUnderlyingPrice 从可匹配资产键的预言机读价。 |
| #39 HPAY | MintableAutoCompundRelockBonus.setToken | configuration.stakingToken 和 configuration.rewardsToken 分别用于质押结算与奖励转账。同一入口计一次。 |
| #59 EtherCartel | EtherCartel.DrugDealer | ceoAddress 是买卖流程中的原生币费用收款方。旧编译器将 DrugDealer 解析为普通公开函数。 |

## 候选如何产生

对给定生产合约的公开入口，沿本合约及继承实现的内部调用、modifier 追踪地址赋值。要求右值可追溯到调用者或入口实参，且同一存储实例的同一字段在公开可达的函数中充当外部记账或定价来源、结算资产或付款目的地。映射键要求存在相容取值，两个不同的已知整数字面键不能配对。读写可以发生在不同交易，两个入口各自的参数可以取相同值。每项证据输出入口、写位置、字段声明、可对应的读位置和权限事实。

两个分支复用⑥的类型化源码、声明解析、输入来源、调用摘要和路径权限事实。⑥-A 以调用者鉴权读取为使用证据；⑥-B 有独立的业务使用规则和结果。A 保留原有入口和范围；B 显式选择生产合约，防止同一扁平文件里的不同实例拼成虚假证据。比较 A 的增量时只对齐已登记的问题入口。

这里回放的是[实验 75 的静态规则](../75-authority-slot-writes/detector.cjs)。Scanner 的⑥正式列使用[实验 86 的端到端结果](../86-full-detector-e2e/REPORT.md)。本轮的 0/4 和 4/4 都按候选阶段计数。

- `candidate` 表示写入与使用匹配，且未识别到约束发起人的既有授权证据。调用者与调用者自己提供的地址相等，可以满足这类检查。
- `caller_gate_review` 表示发现强制执行的既有角色、地址或成员资格检查。权限与业务对象是否相称仍需复核。真实对照为 HPAY 的 setTaxAddresses，同一源码另有两个被用于收费的地址字段，两个写入都带角色检查。
- `personal_payout_review` 表示单一映射键绑定调用者，而且匹配使用均为收款地址。该证据可提示用户修改个人配置；资金是否确实属于该用户需要查看结算逻辑。

## 回放和边界

开发回放输入为四份完整登记源码、固定 solc 版本与生产合约名称；GT 函数只在输出后对照。[输入](inputs.json) · [测试](test.cjs)

在仓库根目录运行：

```sh
node experiments/180-business-config-address/run.cjs
node --test experiments/180-business-config-address/test.cjs experiments/75-authority-slot-writes/test.cjs
```

第一条向标准输出写入结果。对其他可单文件编译的合约，可向 run.cjs 传入与 inputs.json 同格式的清单路径。每项包含源码路径、SHA-256、确切编译器版本和生产合约名。编译或哈希校验失败会显式终止。

合成对照覆盖直接和 helper 写入、前后置鉴权、可选鉴权、调用者自报身份、无条件回滚、确定来源同步、自有和他人的收款键、常量键冲突、继承、重载及不同合约实例。另逐文件比较同时启用 A/B 和单独运行 A 的原始 A 输出。对照用于回归验证，未计入统计分母。

本版的业务使用识别依赖有限的调用形态。自定义支付接口、复杂地址计算、跨实例和代理调用、虚调用分派、复杂路径可行性以及签名授权均可能需要补充分析。未知映射键会跳过，两个动态键可能相等只构成候选。认定越权还需要确认决定权的归属及合法公开配置条件。

[TRACE 单合约回放](../179-trace-sc/REPORT.md)也报出了这四个入口。⑥-B 在这组样本上提供的是可定位的“地址写入—业务使用”证据。要比较筛选精度，须在包含合法公开入口的独立样本上采用同一裁决口径。
