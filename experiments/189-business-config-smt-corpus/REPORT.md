# ⑥-B 全库 SMT、Decider 与 Taint 回测

registry_version 237，117 个纳入案例、99 个项目。对固定的 161 个源码单元重新运行 185 静态前端，115 个有类型化 AST、7 个仅依赖、39 个未取得类型化 AST。142 个入口及证据包与冻结记录逐字节一致。沿用 186 的 59 项静态证明和 8 个初始化子步骤归并，75 个外层入口全部重新执行 SMT。只对归档生产源码评估，不使用 fixed 或 excluded 作为干净负例。[范围与协议](manifest.json) · [源码单元](../183-business-config-corpus/units.json)

## 主结果

按当前⑥-B 宽目标与登记根因去重。需同时满足无预先调用者授权的配置写入，以及所写地址用于业务外调目标或直接收款。首次配置仍在范围内。[范围校准](scope-review.json) · [完整分组与逐 GT 分流](scores.json) · [每条报警的裁决及依据](adjudications.json)

| 项目组 | 终审入口 | 有效报警入口 | 家族 TP | 独立 FP | Other_TP | FN（含缺 AST） | 家族 Precision | 全范围 Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 原 4 个开发项目 | 4 | 4 | 4 | 0 | 0 | 1 | 4/4 = 100% | 4/5 = 80.0% |
| 其余 95 个项目 | 28 | 25 | 17 | 2 | 3 | 9 | 17/19 = 89.5% | 17/26 = 65.4% |
| 合计 | 32 | 29 | 21 | 2 | 3 | 10 | 21/23 = 91.3% | 21/31 = 67.7% |

测试沿用历史 4/95 项目拆分；包括 #113 在内的部分其余项目已在开发中查过。31 个本轮目标由 183 的 36 项按已讨论的语义边界复核而得，去除 #48 的铸币账本键、#96 的失效鉴权、#119 的元数据或版税建议、#155 的外调参数和 #171 的已鉴权主体对象资格。36 项历史分母下实际家族效果命中为 21/36（58.3%）；当前口径排除两项缺 AST 后为 21/29（72.4%）。22 项参考只用于定位分流损失。[历史标注与指标](../183-business-config-corpus/REPORT.md)

29 个有效报警入口复核为 21 个家族 TP 入口、3 个 FP 入口、4 个 Other_TP 入口和 1 个库外已知入口。以全部有效报警为分母，登记 GT 有效入口率为 25/29（86.2%），含有原审计佐证的库外入口则为 26/29（89.7%）。家族 Precision 只计家族 TP 和去重 FP。

## 分流及漏报

| 预筛组 | 入口 | SMT 直送 | Decider 放行 | Decider 排除 | 进入 Taint 的参考 GT | 严格终审命中参考 GT |
|---|---:|---:|---:|---:|---:|---:|
| 有其他权限门槛 | 28 | 0 | 1 | 27 | 0/0 | 0/0 |
| 尚未证明有门槛 | 47 | 8 | 23 | 16 | 22/22 | 21/22 |

114 条写入关系经 SMT 测得 23 条 proved、14 条 not_proved、77 条 unknown。后两项仍经 Decider 审阅。67 份新 Decider 回执全部有效，43 个 compliant、24 个 concern。对同一入口比较 186，最终是否进入 Taint 只改变了 #113。Taint 的 32 份输入使用 31 份新回执，#113 请求与 188 完全一致，按哈希复用其回执。31 份通过输出校验（29 confirmed、2 refuted）；1 份无效。未测去掉 SMT 后 Taint 的因果变化。[逐关系 SMT](proofs.json) · [逐入口分流](routes.json) · [严格终审输出](taint/evaluated.json)

10 个家族 FN 均可定位到具体阶段。

- **缺少类型化源码（2）**　#15 和 TIME 的管理员首设。
- **未成为问题入口候选（7）**　#59、#61、#73、#111 的直接收款和 #74 的库扩展调用在用 185 前端替换 182 时失去；#88 和 #122 的间接字段关系亦未恢复。
- **Decider 分流（0）**　22 个参考问题入口全部进入 Taint。
- **终审引用校验（1）**　XBridge #50 的原始回复是 confirmed，正确指出未授权配置费款收款地址和 router，却引用了 1170 行。对应源码该行全为空白，交付的带行号上下文中没有该行。沿用 182 的整份回复校验，该项记 invalid_answer 并计 FN，未重试。直接批运行的全有效断言因此触发；随后离线读取全部已完成回执单列此状态。[#50 原始回执](taint/receipts/f9e53980b08f635ed26a8ccec5b68b2aed2775d093323ff2e92ef4ec04e3a6a6-taint.json)

## 相对 182 与 Scanner 的变化

182 版全库需 59 个终审入口，本轮为 32 个，减少 27 个（45.8%），另有 67 次 Decider 预筛。两版按同一 31 项口径均命中 21 个家族 GT；独立 FP 从 5 减到 2。当前增加 #19、#40、#67、#113、#136，失去 #59、#61、#73、#74、#111。两个已测版本的家族命中集合并集为 26/31（83.9%），这是存量结果投影，未执行并行组合 Detector。

相对于不含⑥-B 的 Scanner 冻结基线 106/167，本轮净增 #9、#37、#39，投影并集 109/167；182 的对应并集是 110/167。189 新找回的五项均已有其他家族覆盖。与已含 182 的覆盖相并，仍是 110/167。正式选版矩阵维持现有口径，线上只发布研发进度。

## 报警裁决细节

- 两个独立 FP 为 NFTX 子金库首设，以及 Behodler 配置期的 Governable.setDAO。NFTX 工厂实际在一次交易内创建并初始化子金库；这和 #113 的工厂本身首设是两个入口。Behodler 两个继承入口报告了相同开放校准写入，按一项计；已登记的缺陷要求识别提前结束配置期的效果，写入 DAO 本身不能归给该根因。对照了登记源码和当期原审。[NFTX 原审](https://code4rena.com/reports/2021-12-nftx) · [工厂创建与初始化](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3510) · [Behodler 原审](https://code4rena.com/reports/2022-01-behodler) · [配置阶段的登记边界](../../datasets/test_cases/behodler-h1/description/assets/evaluation-reference.json)
- 其他家族正确报警是 RabbitHole 两个 renderer 入口归并为 #119、Stader 的 #125 和 Unlock 的 #131。Gondi Low 16 依据原审和冻结裁决继续单列，不增加 GT。[原裁决](../183-business-config-corpus/adjudications.json)

## 只读核验

从仓库根目录运行，可重新核对 67 份预筛回执、32 份终审回执的请求身份及严格输出、重算分母与覆盖。prepare 和 queue 用于重建输入；decide 和 taint 允许远端派发。

~~~sh
uv run --offline python experiments/189-business-config-smt-corpus/batch.py check-decisions
uv run --offline python experiments/189-business-config-smt-corpus/collect.py
uv run --offline python experiments/189-business-config-smt-corpus/score.py
~~~
