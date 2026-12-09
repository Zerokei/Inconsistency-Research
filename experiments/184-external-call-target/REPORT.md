# ⑥-B 按外部调用目标筛选的全库静态对照

registry_version 237，使用实验 183 的 99 个项目、161 份源码及逐文件生产实例范围。115 份有类型化 AST、39 份编译缺项、7 份仅依赖或接口。模型请求 0。与 182 在全库的 59 个实际送审入口对照，新规则产生 133 个本地待审入口。92 个首次入选，18 个旧入口退出，净增 74 个。保留两条规则的并集为 151 个入口。[固定范围与预算](manifest.json) · [分组与差集](delta.json)

| 项目组 | 182 | 仅外调目标规则 | 共有 | 新增 | 仅 182 | 并集 |
|---|---:|---:|---:|---:|---:|---:|
| 四个开发项目 | 5 | 4 | 3 | 1 | 2 | 6 |
| 其余 95 个项目 | 54 | 129 | 38 | 91 | 16 | 145 |
| 全库 | 59 | 133 | 41 | 92 | 18 | 151 |

## 取样与检测

每个入口沿用 182 的源码 SHA、生产实例、声明行与函数名去重。把每条调用的目标表达式追溯至同一实例、同一字段及相容业务键的地址写入。写入值须来自入口实参或原始调用者。使用 solc 的函数类型识别外部 ABI 调用（含只读查询）和低级 CALL、STATICCALL、DELEGATECALL 等；处理现代和旧式调用选项。没有业务函数名白名单。外部调用无需在本阶段证明具体影响，保留可识别的鉴权事实供后续审阅。写入与读取仍采用原 182 的存储路径、局部别名、内部调用和 modifier 分析。仅以地址为转账实参、普通内部库的扩展方法或原生币 send/transfer 付款，不单独产生“外部合约调用目标”证据。低级 CALL 只证明代码执行了外调，目的地址的链上代码及身份有待审阅。

新增的 92 个入口分布在 42 个项目，其中 71 个的全部候选写入都带有静态识别的调用者门槛，21 个至少有一条写入未识别到该门槛。前者也按要求进入本地队列。门槛是否有效、是否与业务对象匹配，有待终审。数据集标签与裁决只用于选择结束后的差集归类。[检测器](detector.cjs) · [逐入口及读写证据](inventory.json) · [本地待审输入](inputs.json.gz)

## 可评漏报的入口与关系

按此前复核的八个可评首次配置漏报，四个恢复问题入口且有业务关系证据，均在非开发项目。其余四个仍缺对应入口。均为源码和候选对照，尚无 184 的模型裁决。四个恢复项在原 Scanner 已有首次配置覆盖。

| GT | 生产入口 | 新增证据 |
|---|---|---|
| #50 XBridge | XBridge.initialize | 写入 tokenFeeCollector（914），随后成为携带手续费的低级 call 的目标（1072、1091）。同入口的 router 也直接参与外调。 |
| #67 Astrid | AstridProtocol.initialize | 写入 eigenLayerStrategyManagerAddress（3454），直接调用它查询委托及完成退出结算（3784、3802）。 |
| #113 NFTX | NFTXVaultFactoryUpgradeable.__NFTXVaultFactory_init | 首次配置经 setter 写 feeDistributor（3450），工厂创建金库时调用其 initializeVaultReceivers（3382）。日常 setter 自己也新入选，两者分别登记入口。 |
| #136 Vader | Pools.init | 写入 FACTORY（616）后用它部署与铸造合成资产（706、719）；配置的 VADER 也负责查询 UTILS（813）。通过其他有直接业务意义的证据恢复同一登记根因，原 helper 中的余额记账路径仍未恢复。 |

#19 与 #40 的整体赋值成员关系、#88 的解码和汇编存储槽、#122 从局部函数变量进入基类付款逻辑均沿用 182 的处理。即使同项目的 setter 已经入选，以上四个首次配置入口仍然缺失。[原冻结分母](../183-business-config-corpus/scores.json) · [新增证据核对](gt-review.json)

其他关系单列：#119 两个登记初始化入口因元数据 renderer 外调入选；这条证据不能证明实际版税付款。#125 Stader 的 initialise 进入队列，证据是代理选实现。#96 新入选复用失效角色检查的另一个 setter；182 已经对原奖励池入口做过终审。这三项不增加上述四个业务 GT。其他新增入口与同项目已有 finding 仅位置邻近、来自其他管理 setter 或涉及其他效果，未计为业务 GT 恢复。没有据此估计 Precision、E2E Recall 或新增漏洞数。

原有 18 个入口只在 182 入选，其中包含已被原裁决确认的五个家族 GT：#59、#61、#73、#111 的收款地址路径，以及 #74 的内部库扩展 token.safeTransfer。原 182 对 #61 的两个正确入口只计一个 GT。完全替换筛法会漏掉以上业务证据；并行保留 182 时，仅需为 92 个新增入口准备额外审阅。[原逐入口裁决](../183-business-config-corpus/adjudications.json)

## 离线核验

在仓库根目录运行以下命令，分别验证调用类型、全库候选与本地证据包的字节一致性，以及逐案引用。freeze 仅用于建立尚不存在的产物。所有命令均为本地计算。

```sh
node --test experiments/184-external-call-target/test.cjs
uv run --offline python experiments/184-external-call-target/run.py verify
uv run --offline python experiments/184-external-call-target/review.py
```
