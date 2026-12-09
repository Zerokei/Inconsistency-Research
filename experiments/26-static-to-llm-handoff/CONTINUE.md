# 实验 26 接续

## 当前状态

- Static-to-LLM Handoff v1 已完成并通过当前 registry 203 的零模型验收；
- 117/117 项目、6,704 个完整入口、195 条 root trace、1,374 条 typed obligations、1,065 条跨边界 obligations、12 个合法对照和 26 个反序稳定性样本全部通过；
- `acceptance-v3` 保存第一次严格失败：缺 108 个 call edge 与 106 个 argument binding；通用增加每个 frame 的完整直接 `call_facts` 后，最终 `acceptance-v5` 通过；
- 模型调用为 0；实验 25 继续保持延后，不自动恢复。

## 下一步

1. 冻结本实验，不继续在静态层恢复 expected authorization 或漏洞结论；
2. 下一实验以同一模型无关契约比较 Decision API 与 `gpt-6-luna/high` 的语义判断；
3. 先做候选选择、effect/trace 查询及升级路由的小规模开发试验，再决定是否恢复实验 25 的输入表示对照；
4. 不把当前 117 案结果称为 fresh-holdout 泛化率或 Detector recall。
