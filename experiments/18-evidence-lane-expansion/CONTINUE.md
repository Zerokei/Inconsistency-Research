# 实验 18 接续说明

实验已完成。入口为 [REPORT.md](REPORT.md) 和 [evaluation/summary-v1.json](evaluation/summary-v1.json)。

已完成：

- 9 个已知缺口案例作为 development，v3 lane-only 恢复 12/12 缺口并达到 41/41 有效锚点；
- v1 冻结后统一重跑 91 条：87 success / 4 原有环境失败；
- v1 lane-only 为 301/320、86/91，portfolio 为 303/320、87/91；
- v1 全量发现一个源码别名身份回退；保留 v1 后另存通用 focus 身份修复 v3；
- v3 统一重跑 91 条：lane-only 为 302/320、86/91，portfolio 仍为 303/320、87/91；
- lane-only capsule 中位增量 11.89%，portfolio 累计中位增量 100.78%，最大单 capsule 中位增量 12.94%；
- 通用性静态检查、统一配置检查及九案 development/full 字节稳定性通过；
- 0 模型调用，未修改数据集、GT、分类、实验 17 或网页。

不要误读：

- v1 才是冻结后第一次完整回放；v3 看过 v1 的唯一回退，只能称通用后验修复与确认性重放；
- 9 个缺口案例是 development；其余案例是回归集合，不是严格未见语料；
- 302/320 和 303/320 是已知 focus 后的证据保留，不是 Detector recall；
- portfolio 的 303/303 只针对 87 个成功提取案例，4 个环境失败仍未恢复；
- 下一步若做选择性按需补图，应另开实验并冻结触发条件，不能用本实验结果直接宣称新项目泛化。
