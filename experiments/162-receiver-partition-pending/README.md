# 实验 162 · 已证实写入隔离时，将重复待证的权益保留在人工队列

沿用 161 的模型、提示词、同一批 32 项有效初判、7 项项目对照和 2 个构造对照。只有在完整源码证明认证了每个写入的第一层键，且同一效果的两份有效复核均为 indeterminate 时，新增规则才将它从已确认报警移至人工复核。技术失败、正面权益证据或不一致的待证判断保留原规则。回顾 161 的 6 份回执形成规则，再冻结并原样新提交 6 份请求。从未按单个结果挑选或补跑。[预登记](manifest.json) · [应用入口](policy.py)

| 同一开发集、按根因 | 家族 TP | FP | Other_TP | FN | 家族 Precision | 家族 Recall | Twab 此项去向 |
|---|---:|---:|---:|---:|---:|---:|---|
| 149 冻结基线 | 9 | 3 | 3 | 1 | 75.00% | 90% | 已确认报警 |
| 161 原保守规则，首次提交 | 9 | 3 | 3 | 1 | 75.00% | 90% | 已确认报警 |
| 162 规则回放 161 的回执 | 9 | 2 | 3 | 1 | 81.82% | 90% | 待人工复核 |
| 162 冻结后新提交 | 9 | 2 | 3 | 1 | 81.82% | 90% | 该效果排除 |

减少的一个 FP 始终是 TwabController.sponsor 的 Vault 账本归属主张。两次提交的报警集合相同，撤回理由和后续工作量不同。旧回执认为自报记录是否被采信仍不确定，新提交均判断具体主张已被分区反驳。后者即使使用原 161 规则也会撤回。因此，新回执支持报警输出在这一次复测中一致，无法把这次收益全部归因于新增分流规则。[逐根因和状态比较](results.json)

两个版本的业务对照分别认可“指定签发人分区”和“主体自报分区”。前者在两组共 4 次提交中均被判 isolated，后者均被判 effective 并有实际读取表达式作证。这是对复核器的构造对照，不计入真实项目分母。真实样本仅一个开发入口触发该规则，31 个其他开发入口沿用有效初判。7 个项目外对照均没有确认报警。另两个项目外确认分支在静态候选阶段已经漏掉，未触发本轮复核。[对照设计](../161-receiver-partition-entitlement/README.md) · [项目外阳性](../160-receiver-project-positive-controls/README.md)

剩余 1 个家族 FN 为 Decent M-02。剩余 2 个 FP 是 Vader 的 addLiquidity 余额归属和 sync 基础币入账须由 Router 提交的主张。完整开发队列评估标签均已裁决。运行时的 unresolved 表示模型待证，和评估人员是否已判定该项为 FP 是两个字段。本轮保留 162 为开发候选，149 仍为默认。还需独立项目中实际触发复核的样本，验证变更对真阳性和合法操作的影响。

从仓库根目录进行只读核验。评分分别验证 161 和本轮的 6 份回执，再对全部 32 项按根因计分。源码证书、合约对照的重建入口见 [159](../159-receiver-storage-partition/README.md) 和 [161](../161-receiver-partition-entitlement/README.md)。

```sh
uv run --offline pytest -q experiments/162-receiver-partition-pending/test_pending.py
uv run --offline python experiments/162-receiver-partition-pending/trial162.py verify | diff - experiments/162-receiver-partition-pending/results.json
```
