# 实验 110 · 首次配置的条件性源码终审

对实验 109 的 119 个冻结任务做配对比较。119 份入口证据、119 份首判和终审路由均已校验。37 项直接沿用相同的首判结果，82 项以同一份证据和首判答复重新终审。使用 gpt-6-luna / high、原输出 schema、10,000 tokens 上限。原模型回执和 GT 未作修改。[设计与适用范围](protocol.md) · [原实验冻结输入](../109-init-configuration-uses/manifest.json) · [现行分母](../109-init-configuration-uses/canonical-scores.json)

## 配对结果

| 版本 | 规范 GT 命中 | FP | FN | Precision | Recall | 去重机制 |
|---|---:|---:|---:|---:|---:|---:|
| 109 | 43/45 | 18 | 2 | 70.5% | 95.6% | 29/31 |
| 110 v2 | 45/45 | 18 | 0 | 71.4% | 100% | 31/31 |

EtherCartel 的终审指出普通主体可以选定共享市场初值，非零值会封闭后续设置，零值则保留设置机会。PoolTogether Prize Pool 的终审正确区分构造参数为零和非零的两支，并指出开放支的后续受限权限。二者均按条件性源码主张命中；119 份任务的历史部署窗口全部为 unknown。[分数](v2/scores.json) · [逐任务匹配](v2/matrix.json) · [终审输入规则](v2/prompt.txt)

FP 总数持平。GFA 的 Reward.init 与 DVM.init 两条重复改写主张本轮退出；Basin 的 WellUpgradeable.init 和 WalletLibrary.initDaylimit 两条旧已复核的噪声相对 109 重新报警。后者的答复甚至承认任意人可在所有者设定前反复修改，却把“可能成为最后写入者”归到首次设置。[根因裁决](v2/review.json)

119 份任务最终为 76 份报警、38 份待核、4 份排除、1 份未完成。Phoenix leveragedPool.initialize 的终审达原上限 10,000 输出 tokens。保留原回执，继续处理剩余请求，没有重采样。FP 使用原案例内根因去重；未完成也未被当成正确排除。[逐项状态](v2/results.json)

## 对照与外推边界

四组自建 Solidity 正反例共 8/8 得到预期最终判决。四组分别检验指定身份、按账户分隔的写入、常量与可选值，以及允许零值或必然非零的创建前提。八份源码均通过 solc 0.8.17 编译。个别正确排除的答复用 closure_shown 表示普通身份约束，辅助标签仍有歧义。[合成对照结果](v2/control-results.json)

定稿后单次复核实验 101 六份带完整创建证据的真实输入：三个正例均条件性报警，Basin、Lens 的合法路径明确排除，NFTX 子金库待核。其答复已经认出标准工厂在同一调用内创建并初始化，随后将另一个问题（谁可创建自己的 vault 并成为 manager）混进了原命题。合法路径 0/3 报警，但只有 2/3 明确排除。该结果未用于继续改 prompt。[额外六项结果](v2/creation-controls/results.json)

本轮是同一冻结队列上的开发回放，已知两项旧 FN，不能据此估计新项目 Recall。v2 全量终审和八项合成对照合计 586,482 tokens，不含首判复用、v1 或另六项对照。审核停在首个达到 45/45 的完整版本。

## 版本与核验

新版围绕具体对象上的首次决定权取证。若源码允许某个初始条件，主体、缺少的授权和决定权的转移均有依据，则先裁决条件命题；实际部署选了哪一支单独记录。若不足以区分合法与越权，终审需说清哪个事实能在相同前提下改变判断。使用同一 prompt 处理所有入口，材料和提示不带 GT 身份。[v2 终审原文](v2/prompt.txt)

v1 的 17 次调用均收到完整回执，其中五次把行号或源码哈希填入空证据目录的 cited 字段，触发本轮运行器校验并提前结束。没有以 v1 计算全量指标。v2 明示 cited 的合法取值来源，重新组织条件命题与实际部署的判断顺序。回放器对非法引用按原实验的 incomplete 规则逐项记账。每个版本保留独立原始回执，未进行语义重试。

在本目录执行以下只读验证。resume.py 按冻结请求哈希校验新版终审请求，首判始终读取实验 109。旧版运行器因截断状态中断后，该入口只完成尚未执行的请求。再次运行 score.py 验证逐答复根因与两版指标。

```sh
uv run --offline python resume.py v2 verify
uv run --offline python score.py v2
uv run --offline python deployment_controls.py v2 verify
shasum -a 256 -c transfer-pins.sha256
```
