# 实验 159 · 用调用者分区的源码证据复核报警

沿用 registry_version 236、实验 149 冻结的 32 份有效初判和实验 155 的 7 份项目外对照。编译器分析对 29 个开发入口和全部 7 个对照解析到具体实现。其余 3 份保留原判。在 36 个取得具体实现的入口中，仅 TwabController.sponsor 满足完整证明。两次独立提交给模型相同的证据和原始命题，只有两次都明确反驳才撤回该具体效果。[预登记](manifest.json) · [全部 39 项的源码证书状态](certificates.json)

| 完整开发队列 | 家族 TP | FP | Other_TP | FN | 家族 Precision | 家族 Recall |
|---|---:|---:|---:|---:|---:|---:|
| 149 冻结初判 | 9 | 3 | 3 | 1 | 75% | 90% |
| 159，2/2 份复核有效 | 9 | 3 | 3 | 1 | 75% | 90% |

Twab 的委托表、账户观察表和供给总表都以本次直接调用者为第一层地址键。证明展开 22 个函数及实参组合，记录 9 个写入位置与映射的组合，9 处事件均携带经过追踪的调用者参数。第一次答复据此撤回了改动正式 Vault 账本的主张。第二次答复同样承认独立调用只写自己的分区，但把入口注释的身份要求本身视为一项受保护的操作。按冻结规则保留该 FP。两份调用均已完成，最初的两份 DNS 失败独立保存在 receipts 下。7 个项目外对照继续为零报警，均未取得证书。[完整配对裁决及逐根因评分](results.json)

证明器跟踪不可改写的地址参数、内部调用、内部库函数及 storage 引用，分别追踪“某个地址值等于直接调用者”和“存储引用位于该调用者的分区”。碰到外调、汇编、未解析的分派、未归属写入或缺少调用者参数的日志时不出具证明。它只说明这次调用的直接写入和日志来源。调用者可能因自己名下的一条记录取得真实权限，仍须审查谁依赖该记录。规则未改变默认 Detector。[源码证明入口](partition.cjs) · [逐效果应用入口](apply.py)

从仓库根目录只读核验。第一项覆盖库引用、可变别名、全局写入、无归属事件、汇编和自身资格记录等对照。第二项从登记源码重新编译 39 项。最后一项重新验证一阶段及两份复核回执并按冻结根因重算。

```sh
node --test experiments/159-receiver-storage-partition/partition.test.cjs
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/159-receiver-storage-partition/rebuild.cjs verify
uv run --offline python experiments/159-receiver-storage-partition/trial.py verify | diff - experiments/159-receiver-storage-partition/results.json
```
