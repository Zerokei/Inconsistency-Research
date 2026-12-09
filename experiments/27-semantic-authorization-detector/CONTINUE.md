# 实验 27 接续

首轮 `semantic-direct-v1` micro-development 已实现并运行完成，结论为 **micro gate failed，不进入 checkpoint**。

当前有效入口：

- [最终报告](REPORT.md)
- [decision evaluation](evaluation/decision-evaluation-v1.json)
- [evidence sufficiency audit](evaluation/evidence-sufficiency-audit-v1.json)
- [triage evaluation](evaluation/triage-evaluation-v1.json)

固定结果：6/6 项目决策输出有效，106/106 个选中入口已审查；巡检保留 9/10 GT、4/5 semantic anchor、1/1 relation-only boundary、4/4 合法近邻；决策层输出 0 个 Claim，最终 TP=0、FN=10、unknown=0。合法近邻 unsupported Claim=0，但由于无任何正向 Claim，这是空洞安全。主链 12 个模型回合，共 2,336,821 input、48,809 output、16,447 reasoning tokens；连同失败/丢弃尝试共 18 个 CLI 任务、13 个有用量回合。

私有事后审计归纳出四个一般化缺口：

1. modifier、authorization hook 与授权相关 downstream target 未做强制闭包；
2. 共享状态、地址型配置和跨交易 guard 未组装成多入口 relation packet；
3. Detector 候选阈值与 Validator 最终漏洞确认阈值混用；
4. fallback、calldata parser、trusted forwarding 等 caller-context transformation 缺少独立巡检容量。

若继续，下一版只在同一 6 组 development 上修改上述通用能力，先做离线 packet 充分性回归，再运行 Luna High。不得把这 6 组称为测试集，不得用其逐案答案写专案 Prompt。只有 semantic anchor ≥4/5、合法近邻 unsupported Claim=0、Claim/引用校验通过且成本在新冻结预算内，才物化 checkpoint 顺序。

本实验没有修改数据集、GT、预分类、实验 26、网页或关系型 Detector；没有授权后续模型运行、checkpoint 揭示、commit 或 push。

