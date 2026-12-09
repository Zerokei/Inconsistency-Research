# 接续

实验58已完成 ABR-2：

- 旧静态 Detector 目标0/2，新 `effect_subject_entitlement` lane 2/2；
- 16条生产候选全部进入一次性 Luna High 检测，GT关系2/2、目标效果分支2/3；
- 2条合法近邻均 refuted，误报0；没有额外 confirmed 候选；
- 18/18原始输出通过核心身份/证据/方向裁决，旧辅助枚举硬约束只接受3/18；
- v1 Schema 的API拒绝与中断历史保留，v2的18个真实模型回合无重采样；
- 未修改GT、分类、数据集、网页或实验54–57。

恢复时先读 `REPORT.md` 与 `evaluation/evaluation-v2.json`。只读复核使用 README 中四条生成检查和定向pytest，不运行模型。

建议下一步先另开实验冻结 Taint response v3：保留 `authorization_status`、`activation_status` 和两个独立方向谓词，重新定义或移除会主宾混淆的辅助枚举硬联动。接口稳定后再做 ABR-3（Vader两个origin关系），不要回写实验58原始输出或重跑BendDAO漏判分支。
