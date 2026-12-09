# 实验 97 按 finding 复算（registry 211）

两版均覆盖 9 个目标中的 8 个。新增的 Vader V1 基础资产身份缺陷在 `Pools.swap` 和 `Pools.mintSynth` 均被正确报告，每版合计 1 TP。唯一 FN 是 BabySwap V-1。实验 98 增补计奖源码后的回答属于另一轮输入。

| 126 入口全量回放 | 通用版 | v28 |
|---|---:|---:|
| 报警入口数，仅供诊断 | 22 | 16 |
| 同家族独立 TP / FP / FN | 8 / 2 / 1 | 8 / 0 / 1 |
| 同家族未决报警根因 | 6 | 3 |
| 家族外主张，单列 | 2 | 2 |
| 已裁决同家族 Precision | 8/10（80.0%） | 8/8（100.0%） |
| 假设未决主张全部为 FP 时的 Precision | 8/16（50.0%） | 8/11（72.7%） |
| 冻结回答对更新目标集的 Recall | 8/9（88.9%） | 8/9（88.9%） |

**范围与身份。** 保留实验 97 的 8 个家族目标（017、025、043、056、057、066、069、072）及其[既有严格理由](strict-review.json)，仅追加 `(vader-h14, AC-BASE-IDENTITY-01)`。Anyswap 两个相邻入口沿用[此前同家族复核](babyswap-v1-r3-rescore.md)的 057 身份；此处只计外部对象未经认证导致资产付给该对象的机制，未另给 permit 的 fallback 或业务指令绑定子问题加分。SafeMoon 的两个入口、Pickle 的两个 Jar 参数分别归入各自同一个 GT。两版原始输出及输入沿用 registry 204。该召回率仅适用于这批目标。

**误报。** 通用版将 NOVO 两个入口的等级缓存解释成取得待遇，合计一项。Visor 的提款报警将账户对自身份额的授权解释成可支配第三方权益，计一项。v28 在 NOVO 的报警明确否定等级解释，指出已登记的代扣授权缺失，归入家族外。两版的 Behodler 配置窗口报警均属首次配置类；通用版的 Vader 同步会计报警沿用 H-12 的范围外裁决。[历史复核](../91-full-entry-parameter-taint/alert-review.md)

**未决。** 两版各有 Vader 的奖励资格和流动性份额两项待核。通用版另外有 Vader 债务资产、兑换中普通 token 的独立主张，以及 BabySwap 的收费义务和中间币余额归属，共六项。v28 另外有 BabySwap 的 WETH 余额归属，共三项。这些报警均已由模型确认，待核的是评估者对该主张真伪的裁决。主表的两行 Precision 分别反映已有裁决和保守假设。

[逐参数裁决、GT 身份、输入文件哈希和计数](vader-registry211-finding-rescore.json)覆盖全部报警入口。每版按裁决状态对 group 取集合，在同一版内重复添加入口记录不会改变指标。GT 更新见[增补事务](../../misc/dataset-workbench/evaluation-reference-extensions/20261121-vader-base-identity-v1/applied.json)。
