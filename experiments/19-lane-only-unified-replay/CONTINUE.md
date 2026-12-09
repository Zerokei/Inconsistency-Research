# 实验 19 接续说明

实验已完成。入口为 [REPORT.md](REPORT.md) 和 [evaluation/coverage-v1.json](evaluation/coverage-v1.json)。

已完成：

- 冻结 lane v3、target-scope 适配器、117 案 active plan 与 419 个有效锚点；
- 2 案 smoke 覆盖实验 16 普通计划与 Yield dependency-only 计划；
- 117/117 正式提取成功；
- lane-only 为 418/419 锚点、116/117 案例完整；
- 实验 16 cohort 为 99/99、26/26，实验 17 cohort 为 319/320、90/91；
- 唯一缺口为 ALP / StableCoinVault V-1 的 `E-code-3`；
- 253 个 facts/capsule 文件哈希和字节数通过，只读 evaluator 重放逐字节一致；
- 0 模型调用，未修改数据集、GT、分类、实验 16–18 或网页。

不要误读：

- 418/419 是已知 focus 后的源码证据保留，不是 Detector recall；
- 117 案来自已参与前序开发/回归的固定 cohort，不是严格未见语料；
- unresolved 数量是结构标记，不是漏洞数量；
- portfolio 不作为默认方案，历史结果仍保留但不在本实验物化。

下一步另开实验 20，研究无 GT focus 的静态候选生成。先测 candidate recall、top-k 位置、候选量与数据量，不直接进入漏洞语义判断。不能只删除现有 `focus_locations` 后冒充盲测；实验 16 的 optimized roots 曾受已知缺口影响，应重建中性 compilation context，或把首轮明确降格为 context-conditioned pilot。
