# 接续

实验59已完成 ABR-3：

- 新 `ambient_origin_effect_subject` lane 在一份 4,021 行登记源码中从旧式 867 条宽 claim 收敛出 4 条生产候选；
- 两个目标语义家族静态2/2、端到端2/2，并投影到6/6条登记GT记录；
- Pools 被正确 refute；Synth 被 confirm，但仅作为待独立复核的GT外发现，不计TP/FP；
- USDV、VADER 两条显式 allowance 合法近邻均 refuted，误报0/2；
- 6/6 Luna High回合与核心输出有效，21次查询，无语义重采样；
- 简化后的Taint接口解决了实验58辅助枚举的主宾歧义，但 `effect_reachability` 在合法对照上仍有命名歧义；
- 未修改GT、数据集、分类、网页或历史实验。

恢复时先读 `REPORT.md` 与 `evaluation/evaluation-v1.json`。只读复核使用 README 中五条命令，不运行模型。

建议下一步另开实验，轻量冻结实验57–59三条 Replacement lane 的统一 Detector v1，并用未参与规则开发的独立 cohort 做一次整合验证。不要把分阶段累计的8个家族/12条登记记录直接称为统一 Detector 的泛化召回率，也不要回写本实验的冻结模型输出。
