# 实验 97 · 通用 Taint 对 Task Builder 全入口的回测

通用版在全部 126 个冻结入口上实际调用一次 Luna high。与 v28 相比，严格入口 Precision 从 8/16（50.0%）降至 8/22（36.4%），去重机制 Recall 同为 7/8（87.5%）。两版严格命中的 8 个入口完全相同。按既定的严格 Precision 至少 50% 门槛，v28 继续作为全入口默认版本。14 个入口改变最终判断，另有 1 个入口只改变内部一个参数的判断。[15 项逐入口差异、最终理由与参数](changes.md) · [126 项配对矩阵](comparison.json)

## 比较口径

沿用 registry 204 的冻结输入与 GT，40 个项目、126 个入口、138 个地址判断、44 个源码文件。复算全部 v28 请求哈希，逐入口保留原请求的 input 字符串、模型设置及输出格式。包括原有的 11 份 modifier_context。通用版沿用实验 96 A 的正文，按参数列出已有代码位置和实参序号，去掉各种观察追问；对实验 96 原先 10 个样本重建时，请求逐字节符合其 A 臂指纹。结构化输入仍包含每项观察的类型和全部证据。两臂只有 instructions 不同。模型均为 gpt-6-luna high，输出上限 16,000，无工具。通用版实跑 126 次，无重试；对照沿用 v28 保存的完整结果。[冻结方案](protocol.md) · [逐请求与证据指纹](manifest.json) · [原 registry 快照](../71-forwarding-census/v4/registry-204.json.gz)

| 指标 | v28 | 通用版 |
|---|---:|---:|
| 严格匹配入口 / 报警 | 8/16 | 8/22 |
| 严格命中机制 / 目标机制 | 7/8 | 7/8 |
| 报警 / 排除 / 待核 | 16 / 98 / 12 | 22 / 94 / 10 |
| 57 个合法对照中报警 / 排除 / 待核 | 0 / 53 / 4 | 0 / 52 / 5 |
| 不完整 | 0 | 0 |
| 输入 / 输出 tokens（126 份回执） | 394,608 / 510,277 | 357,648 / 480,697 |

两臂均严格命中 017、043、056、057、066、069、072。043 有两个命中入口。025 均找到报价进入计奖消费者的证据，并对未提供的消费实现留待核实。056 两端及 057 的付款人与获权方在通用版理由中均能区分。未登记入口按相同的严格 GT 口径进入报警分母，其真实性须另行裁决；新增报警均落在未标注组。[逐 GT 的严格理由](strict-review.json) · [逐参数裁决和用量](scores.json)

## 哪些判断变了

| v28 → 通用 | 数量 | 入口 |
|---|---:|---|
| 排除 → 报警 | 4 | Vader repay、Anyswap anySwapOutExactTokensForNativeUnderlyingWithPermit、Visor withdraw、NOVO transfer |
| 待核 → 报警 | 3 | Vader sync、BabySwap swapExactETHForTokens、BabySwap swapExactETHForTokensSupportingFeeOnTransferTokens |
| 报警 → 待核 | 1 | BabySwap swapExactTokensForETH |
| 排除 → 待核 | 3 | Maia addLocalToken、Gondi refinanceFull、BabySwap swapExactTokensForETHSupportingFeeOnTransferTokens |
| 待核 → 排除 | 3 | Gondi repayLoan、BabySwap swapTokensForExactETH、BabySwap swapExactTokensForTokensSupportingFeeOnTransferTokens |
| 入口同判，参数变化 | 1 | Vader swap 的 base 仍报警，token 由排除变为报警 |

112 个入口的最终枚举相同，其中 15 个持续报警、91 个持续排除、6 个持续待核。在 17 个含 direct-argument 的入口中，已知目标两版都严格命中 2 个，报警从 2 个增至 3 个，变化的是 Visor withdraw。其余 109 个入口的报警从 14 个增至 19 个，严格命中均为 6 个。此次同时移除了各类追问，不能将 Visor 的变化单独归因于 direct-argument 的那一句。

## 怎样理解差异

- **对象是否能为自己作证。** Visor withdraw 的两个回答都看到 owner 声明和销毁份额。v28 把声明的账户与被扣份额的账户对齐；通用版依据缺少独立认证报警，却没有指出另一个账户的哪项权利受影响。与此相邻的 GT 存款入口，两个版本都能指出其他份额持有人受到影响并严格命中。
- **写入状态何时构成权限。** NOVO transfer 上，通用版直接把写入 tier 认作授予资格，v28 进一步核查其是否参与本次待遇。Vader sync 上，两版都发现另一地址的账项被更新；v28 留待确认账项的后续用途，通用版接受写入本身作为结论。
- **同类入口对缺失消费者的解释。** BabySwap 的 6 次入口翻转并非同一方向。通用版有时按“factory 没直接出现在计奖调用”忽略中间报价，有时追到相同消费者并保留疑问，另两次转而确认费用或余额相关的其他风险。登记目标 025 的数据流与证据上限始终识别正确。Gondi 两个合法入口也在相反方向调整了对缺少基础检查实现的判断。
- **有些新增报警值得另行核对。** Anyswap 的相邻入口由通用版明确区分持有人给予路由器的代扣许可与实际收款对象。Vader repay 的新答复也具体指出了余额读数与另一类权益的联系。单凭未登记不能把这两条作为已证实误报。对每一条变化的前后理由见[逐项复盘](changes.md)。

本实验是同一历史候选集上的配对回测。每个入口每臂只有一个最终答复，逐案说明呈现模型答复采用的判断依据，未分离采样波动与提示词的因果贡献。结果支持在该批候选上保留 v28 的定向追问组合。它仍未独立测量每一种追问的贡献，也不估计未进入 Task Builder 的漏报。

## 只读核验

在实验目录分别执行下列命令。第一项核对 126 份原始回执并复算全部参数判决。第二项核对冻结数据清单、逐 GT 复核、合法对照和全部变化。第三项校验逐入口展开文本。

```sh
uv run --offline python experiment.py verify
uv run --offline python comparison.py verify
uv run --offline python details.py verify
shasum -a 256 -c results.sha256
```
