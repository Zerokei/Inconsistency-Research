# ⑥-B 182 版全库 E2E

registry_version 237。99 个项目包全部进入评测，59 个候选入口全部收到有效终审回执。按 167 个已登记根因对照 Scanner，⑥-B 净增 4 项，均来自开发项目；其余 95 个项目净增 0 项。并集从 106/167 增至 110/167（63.47% → 65.87%），剩余 57 项。这是同一快照的并集投影，正式矩阵仍使用现有选版。[可复算汇总](scores.json) · [29 个报警及逐条裁决](adjudications.json)

| 项目组 | 送审入口 | 模型报警 | 家族 TP | FP | 可评 FN | 未能编译的家族 GT | 家族 Precision | 全范围实际检出率 | 可评家族 Recall | 新增 GT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 四个开发项目 | 5 | 5 | 4 | 1 | 1 | 0 | 4/5 = 80.0% | 4/5 = 80.0% | 4/5 = 80.0% | 4 |
| 其余 95 个项目 | 54 | 24 | 17 | 4 | 11 | 3 | 17/21 = 81.0% | 17/31 = 54.8% | 17/28 = 60.7% | 0 |
| 合计 | 59 | 29 | 21 | 5 | 12 | 3 | 21/26 = 80.8% | 21/36 = 58.3% | 21/33 = 63.6% | 4 |

家族 GT 按 Scanner 根因主身份去重。Precision 分母为登记家族真阳性与逐项复核的独立误报。全范围实际检出率把三个无可用类型信息的目标留在分母；可评 Recall 和 FN 则将这三项单列。开发与其余项目分别有 7、160 条所有家族的 GT，其中⑥-B 适用 5、31 条；开发组还包括 HPAY 的首次初始化 #40，不能用最初的四例作为四个完整项目的全部分母。[逐项家族适用性，第一批](gt-first.json) · [第二批](gt-middle.json) · [第三批](gt-last.json)

## 命中和净增

| Scanner ID | 新增项目与入口 | 实际恢复的登记根因 |
|---|---|---|
| #9 | Curves · setCurves | 决定手续费记账来源 |
| #37 | Rikkei · setOracleData | 按资产替换价格源 |
| #39 | HPAY · setToken | 同时改写质押和奖励结算资产 |
| #59 | EtherCartel · DrugDealer | 重设协议费用收款人 |

其余项目的 17 个家族真阳性均已覆盖。另命中家族外的 #131 Unlock 公开初始化，已有首次配置家族覆盖。因此该版本独立匹配 22/167 个登记根因，18 项与现有家族重叠。Gondi 的库外报警单列。[原 Scanner 基线](baseline.json)

开发实验 182 的 5 份请求本次均重新调用模型，核验其请求哈希与原版完全一致。四个原开发问题仍全数确认；HPAY.setTaxAddresses 由上次弃权变成本次报警，模型虽然读出了 DEFAULT_ADMIN_ROLE，却将先经另一个入口抢得管理员的后果归给 setter，按入口计 FP。独立 #40 指向 initialize，仍然漏检。该变化是在相同输入下的两次观测。

## 入口、对照与漏报

59 个入口中，29 个 confirmed、27 个 refuted、3 个 unresolved。29 项报警逐入口复核为 22 个家族正确入口、5 个 FP、1 个家族外正确入口及 1 个库外已知问题。Cryptbond 的两个正确入口对应同一 #61，因此 22 个正确入口折叠为 21 项家族 GT；按入口计的家族 Precision 为开发组 4/5、其余组 18/22、全库 22/27（81.5%）。按报警工作量看，24/29 项有登记或原审依据，包含 Unlock 和 Gondi。

五项 FP 中，Apollo 的仅限初始化阶段子步骤、HPAY 的角色受限 setter、Cryptbond 和 NETM 的正常所有权转移入口，均把其他入口的授权缺口归到本入口。另一项 Behodler 的配置期治理抵押资产写入已核对原审；报告中的强扣押金、提案参数改写及库内补录的提前关闭配置期都与该主张不同，按本轮未获佐证计 FP。[Behodler 原审](https://code4rena.com/reports/2022-01-behodler)

库外报警 Gondi Pool.confirmBaseInterestAllocator 与当期原审低危项 [16] 同根：现任 allocator 为零时，首次确认不核对所有者提名地址。原评审指出该阶段一般没有池内资金，实际损失取决于部署条件。此前研究也记录过同一问题。依用户决定只报告，未写入 GT，也未加入上述四项增量。[Gondi 原审](https://code4rena.com/reports/2024-04-gondi#16-attacker-can-set-arbitrary-allocator-in-case-cachedallocator--address0)

12 个可评漏报为 #19、#40、#48、#50、#67、#88、#96、#113、#119、#122、#136、#155。Lybra 三个已送审入口均弃权，影响 #96 的召回。GymVaultsBank #15、TIME 代币管理员首设和 yAxis #171 的对应证据文件均未取得类型化 AST。它们仍留在 36 个全范围目标中。

## 冻结范围与核验

以 registry 237 的 test_cases 为范围，覆盖 117 个登记案例；沿用实验 119 的项目边界归并为 99 包。按项目和文件 SHA 去重，共纳入 161 份源码，其中两份为已登记重建源码；排除两份公开复现文件。每份源码显式登记生产合约和仅依赖段；生产合约参照原文件、合约声明与组件用途预选，开发四案保留 182 的生产实例。接口、测试、示例和框架依赖不独立产生任务。[源文件、实例和编译版本](units.json) · [清单与预算](manifest.json)

沿用 182 的单文件编译和静态规则。115 份文件取得类型化 AST，39 份含外部导入的文件未编译通过，7 份只有依赖或接口。98 个项目至少有一份类型化生产源码，其中 19 个另有编译缺项；yAxis 的生产文件未能编译。32 个项目产生终审请求，67 个项目未产生请求。[逐文件处理状态](front.json)

终审模型、提示词、证据结构和输出预算与 182 相同，按开发/其余分组重新发起全部 59 次调用，未使用历史答复替代本次裁决。独立按全部 167 条登记参考及绑定源码判定家族分母，复核者在归类阶段不读取本次模型输出。所有请求、逐入口答复、版本、源码位置及评估来源均已保存在实验目录。[请求哈希](requests.json) · [逐入口结果](results.json) · [证据哈希](evidence-lock.json)

以下命令在仓库根目录运行。verify-scope 校验归档范围、源码和依赖段；front 从源码重算全部静态任务，并与冻结字节比对；run.py verify 离线重放原始回执；score 复核两组计数与覆盖并集。

```sh
uv run --offline python experiments/183-business-config-corpus/verify-scope.py
uv run --offline python experiments/183-business-config-corpus/front.py
uv run --offline python experiments/183-business-config-corpus/run.py verify
uv run --offline python experiments/183-business-config-corpus/score.py
```
