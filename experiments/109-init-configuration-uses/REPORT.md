# 实验 109 · 初始化配置的写入与使用

以实验 107 的 119 份版本绑定任务做配对回放（100 个历史项目、116 个入口）。固定 Detector、首判与终审 prompt、模型、推理强度、条件复判以及输出预算。各任务只增加 `configuration_writes`，冻结时逐项剥离该字段后与实验 106 旧输入做深比较。按 registry 218 的 Unlock 首次授权口径计分。开发时已知 Vader 的缺证情况。[输入与哈希](manifest.json) · [模型输入](inputs.json)

## 全量结果

按 registry 218 已确定的规则计分。119 份首判中 82 份走终审，共 201 个完整回合。按任务计 72 份报警、43 份待核、4 份排除。历史窗口全部未知。[逐任务矩阵](matrix.json) · [逐答复裁决](root-review.json) · [去重分数](scores.json)

| 版本 | TP | FP | FN | Precision | Recall | 去重机制 |
|---|---:|---:|---:|---:|---:|---:|
| 实验 107 | 44 | 19 | 3 | 69.8% | 93.6% | 30/31 |
| 实验 109 | 45 | 18 | 2 | 71.4% | 95.7% | 29/31 |

- Vader Utils 恢复一份任务，对应三个归档 finding。新包提供组件被用于外部调用的源码。模型在首判就确认普通首次调用者能指定五个组件地址并消耗机会；其答复没有引用 assetChecks，单次回测不能证明哪一条新增证据决定了结果。[首判](receipts/46095a85526dc7b3c58da60cbe5c83d26203d947c17aca85ed1807d95e7a2df4-first.json)
- EtherCartel 的 seedMarket 退为待核。模型承认调用者决定市场初值，却转而要求证明 collectDrugs 通过 initialized 检查后的具体效果。包中也有 marketDrugs 在 sellDrugs 中的更新，但所选片段没有展示该量进入定价的过程。上轮已按初值决定权命中。[终审](receipts/ca416903b4feb8957e469bc34d6965ecfd93f458bc375e674cf6dc2ee7b3a9c0-review.json)
- PoolTogether Prize Pool M-06 退为待核。终审已指出 drawManager 为零时的任命权及 closeDraw、withdrawReserve 两项后果；因实际构造参数未知，归入 material_source_uncertainty。按部署前源码风险口径，零与非零的两个条件分支均已有解释，未知的是实际实例落在哪一支。同批另一个版本的任命入口仍获确认，finding 身份按冻结范围分别归属。[M-06 终审](receipts/94b4a8066d5a0aaf6bb70ca6a46142d5aad2e0c11764d7bdd2988baf269f0b73-review.json)
- 与 107 对照，新增 Phoenix 的版本初始化和 INIT Capital 的 swapHelper 首设两项 FP，均属于原资料已复核但未获同根因佐证的主张。少报 Basin 两项和 Wallet 的 daily-limit 一项。GFA Reward 仍把可重复费率改写列为首次配置；NFTX assignFees 的答复认出了常量，却仍把触发本身当成可报警的配置权。[历次原资料复核](../99-initialization-audit/primary-review.md)
- 总量 563,521 → 862,821 tokens（+53.1%），其中输入 352,501 → 663,439，输出 211,020 → 199,382。机制命中和成本均未改善。对照支持配置用途可恢复，但单轮增减包含模型判定波动，不宜据此替换全量默认。

## 取证范围

沿冻结入口可解析的本地调用及修饰器，按声明提取赋值的左侧存储及右侧表达式。区分当前函数形参、字面量、直接调用者、状态引用和其他表达式。辅助函数形参仍指该函数局部形参。保留原有创建路径、构造函数、初始校验及权限使用证据。字段记录源码中的声明上下文；实际代理存储、部署与授权归属需要另外判断。

在同一合约或已解析基类中按声明查找其他函数对该字段的使用。区分条件中的调用目标、其他调用目标、算术、条件及其他读取，每个变量每种用途取最短一段源码，同时给出可选片段数。源码引用属于直接语法关联。多步值传播、汇编槽、复杂别名、字段内不同下标及完整运行时部署关系仍有局限。复合下标与成员写入按根声明组织，不能据此认定两个元素相同。构造阶段的来源和业务合法性由裁决者结合源码判断。

共 97 份任务获得写入，96 份获得后续读取。30 份有算术使用，51 份有普通调用接收者，13 份有 guard 中的调用接收者，9 份有 if 条件中的调用接收者，各数可重叠。原包仅 1 份有非空的 creation_sites；新规则没有扩大创建路径检索。Vader Utils 的 POOLS 取到了 assetChecks 中的 isAsset(debtAsset) 判断、getRewardShare 中的分支和金额读取。正反对照覆盖费率计算、配置组件参与判断、写死常量、局部同名形参及另一合约的同名字段，在编译绑定和语法回退两种模式均通过。

## 核验

以下在本目录运行。build.cjs 带 --verify 时只读重建并逐字节比对证据包；省略它会重建 inputs.json。retest.py run 会发送请求。verify 使用归档回执检查请求内容和裁决路由。score.py 以逐答复哈希绑定的人工根因判断离线复算统计。

```sh
node verify.cjs
node --max-old-space-size=8192 build.cjs --verify
uv run --offline python retest.py verify
uv run --offline python score.py
```
