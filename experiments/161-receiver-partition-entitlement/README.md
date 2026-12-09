# 实验 161 · 查明调用者自己的记录能产生哪项权益

复用 159 的全量源码证明和 149、155 的有效初判。只对同时有证明和原报警的入口复核，每项按完全相同的请求提交两次。两次均判断为存储隔离已反驳原主张或只剩名义调用限制，才移出确认报警。有效权益必须给出可在中性源码中逐字定位的表达式。缺少独立权益证据时保留初判，并记录具体缺口。[预登记](manifest.json) · [应用及校验](rights.py)

| 样本和口径 | 观察结果 |
|---|---|
| 32 项开发集，registry_version 236 | 9 TP、3 FP、3 Other_TP、1 FN，Precision 75%、Recall 90%。沿用全部 32 份有效初判。 |
| 7 项调优项目外对照 | 无新报警，均未触发复核。 |
| 两个构造对照，各重复两次 | 认可指定签发方的记录时，两次均为 isolated。改为认可自报记录后，两次均为 effective，且提供读取记录的源码依据。 |
| TwabController.sponsor | 两份有效答复均为 indeterminate。按预登记继续计作报警，该根因为既有 FP。 |

构造对照采用同一份初始命题、写入函数和发行流程。两份合约只在资格查询读取哪一个分区上不同。本实验直接检验收到该命题后的复核行为。两项均为自建软件测试，不计入真实项目的 Precision 和 Recall。所有 6 份新答复有效。[对照生成与源码](controls.cjs) · [真实和构造样本全部回执判词](results.json)

Twab 两次答复均承认普通调用者无法改动正式 Vault 的记录。剩余疑点是调用者可以在自己的分区留下可查询的状态，当前任务包没展示其他组件如何将该状态作为受保护资格的依据。就这条已知误报而言，模型已把不确定性定位到读取记录的一方；保守政策仍把该效果留在已确认报警中。两份答复一致仅说明此次观察，模型重复提交的总体稳定性尚未测量。

```sh
node experiments/161-receiver-partition-entitlement/controls.cjs verify
uv run --offline pytest -q experiments/161-receiver-partition-entitlement/test_rights.py
uv run --offline python experiments/161-receiver-partition-entitlement/trial161.py verify | diff - experiments/161-receiver-partition-entitlement/results.json
```
