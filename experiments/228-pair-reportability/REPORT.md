# 权限不一致是否值得报告

实验 228 沿用 [225 的对照批次](../225-pair-consequence-prompt/REPORT.md)。17 次请求均收到有效回执。按报告价值判定后，找回了 Centrifuge #7 和 yAxis #171，各命中一个入口。新增两个误报，均为 yAxis 的相邻配置入口。

## 结果

| 指标 | 实验 225 | 实验 228 |
|---|---:|---:|
| 有效回执 | 17/17 | 17/17 |
| 报警函数对 | 3 | 7 |
| 对级 TP / FP / Other_TP | 2 / 1 / 0 | 4 / 3 / 0 |
| 对级 precision | 2/3（66.7%） | 4/7（57.1%） |
| 四个可达 GT 去重 recall | 2/4 | 4/4 |
| 六个目标入口命中 | 2/6 | 4/6 |
| 八个指定目标函数对命中 | 2/8 | 4/8 |

Centrifuge 的四个参照中，仅第 2 对 `mint ← redeem` 报告。回执说明第三方能决定替持有人何时领取，消耗其额度，份额仍转给本人。模型给出低危，未明确说明持有人按原额度提交的后续领取可能失败。两条 `deposit` 参照以及 `mint ← withdraw` 均以领取对象固定为由排除。

yAxis 两个目标参照中，第 15 对 `addStrategy ← reorderStrategies` 报告，模型给出低危。它指出 strategist 能将获准策略关联到未获准的 vault。第 14 对 `removeStrategy ← reorderStrategies` 仍被排除，回执认为移除记录和退出流程可以解释下架后的清退。原 M-13 将增删两个入口都列为受影响范围。

INIT 第 7 对和 Maia BranchPort 第 8 对继续报警。七条报警中，模型评六条低危、一条影响待定。按严重度分布描述模型输出，计分只看报告判据。其余十对均判 dismiss。开发案例外六对仅第 11 对报警，未发现新增 GT。

| 计作 FP 的参照 | 相对 225 | 按冻结依据复核 |
|---|---|---|
| 第 11 对 RootPort `setCoreRootRouter ← initializeCore` | 保留 | 模型认为替换核心 agent 也应遵循初始化时的登记要求。两个入口均由 owner 控制，下游是否因此赋予有效权限仍待证。模型给出影响待定。 |
| 第 16 对 yAxis `setCap ← reorderStrategies` | 新增 | 模型把 vault 准入要求扩展到调整策略上限。涉及上限和条件性资产操作的代码可定位，原 M-13 与对应修复只涵盖增删策略，现有独立裁决未支持这条配置义务。 |
| 第 17 对 yAxis `setConverter ← reorderStrategies` | 新增 | 模型把同一准入要求扩展到为 vault 设置已获准的 converter。预先配置是否被允许，以及未获准 vault 是否能实际使用该配置，均待证。 |

四个新增报警里两个命中原 GT、两个按冻结口径计 FP，原有三个报警全部保留。单轮的机制召回提高与对级 precision 降低同时发生。开发集中相邻入口的政策疑点仍可供人工复核；扩大报告范围后把这些疑点直接当成额外真阳性会改变评分依据。

[逐对理由与模型评级](results.json) · [分组与误报差集](scores.json) · [原始回执](receipts/) · [原裁决](../207-pair-taint/judgments.json)

## 设计与计分

- 沿用 registry_version 247、实验 210 的 state 源码包、17 对候选的顺序、模型 gpt-6-luna、high 推理预算和 8,000 输出 token 上限。每对最多提交一次。
- 仅调整 instructions 与响应 schema。先判断同一主体或对象上有无可生效的权限差异，再判断是否有足够源码证据向维护者报告这项机制及后果。严重程度单列，允许低危、信息或影响待定的报告。
- 只把有效回执的 `report` 计为报警。依照 [207 的冻结裁决](../207-pair-taint/judgments.json) 核对 A、指定 B 的谓词及根因。按对计 TP、FP 和 precision，按四个可达 GT 根因去重计 recall。为便于与 225 比较，缺乏独立 GT 支持而被报告的政策疑点仍按原口径计 FP。另列开发集外六对。
- 基线报警为第 7、8、11 对，前两对对应 INIT 与 Maia，第 11 对 RootPort 为 FP。新增误报指基线未报而本轮报出的 FP，误报净变化另扣减本轮消失的旧 FP。一次运行只衡量本次输出。

## 核验入口

[提示词](prompt.txt) · [请求与依赖哈希](manifest.json) · [运行及计分](review.py)

在仓库根目录执行 `uv run --offline python experiments/228-pair-reportability/review.py status` 可只读检查 17 个请求及本地回执状态。批次结束后用 `verify` 只读重算逐对判词和分组结果。`run` 会为尚无回执的请求各发起一次外部调用。
