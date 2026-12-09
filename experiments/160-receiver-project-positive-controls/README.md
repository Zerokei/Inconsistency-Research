# 实验 160 · 两个调优项目外的已知来源授权分支

取实验 115 已确认具有来源授权分支的全部 3 个复合 finding。按项目、协议及源码字节排除 149 调优项目和 155 对照项目后，Curves 被排除，余下 TrustPad 的迁移来源分支和 RabbitHole 的 Receipt 分支。两者均属于 registry_version 236 的纳入案例。项目及源码哈希在本轮运行前冻结。历史范围评审已见这两项，全库工作量实验也已记录过候选数，这是一组按项目隔离的回顾性阳性对照。[选样和哈希](manifest.json) · [既有分支裁决](../115-cross-contract-public-substep-scope/REPORT.md)

| 项目 | 冻结阳性分支 | 原始候选 | 到达 Decider | 到达 Taint | 端到端结果 |
|---|---|---:|---:|---:|---|
| TrustPad | 迁移操作的来源身份 | 0 | 0 | 0 | FN |
| RabbitHole | 工厂授予 Receipt 的来源身份 | 0 | 0 | 0 | FN |

直接在两份注册项目输入上重跑 149 的默认构建。两者在原始静态分析阶段就产生零候选，159、161 的后置复核亦无输入。在这两个已确认分支上，端到端 TP 0、FP 0、Other_TP 0、FN 2、待裁决 0，Recall 为 **0/2**。全程无报警，Precision 无分母。两例只覆盖复合 finding 的相应子命题，与开发集十个核心 GT 分开报告。全库 Recall 和 Taint 对这些分支单独送审的表现仍未知。[源码重放结果](results.json)

TrustPad 的注册源码含上游外调，但静态分析将该调用点记为未解析到生产实现。RabbitHole 的注册包只含 Receipt 和 Tickets 两份源码；实验 115 所核对的上游 QuestFactory 文件不在该包中。前者需要更可靠的接收端绑定，后者需要同版本上游来源。两项目分别有 21 和 7 个未解调用点，这些数字不能作为另外的 FN。[TrustPad 调用点](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2475) · [冻结输入](manifest.json)

从仓库根目录运行下面的只读核验，会重建项目隔离清单，从冻结的原始生产源码重跑默认入口并与结果逐字段核对。

```sh
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/160-receiver-project-positive-controls/check.cjs verify
```
