# 受托执行家族的召回复测

**按目标 finding 的授权根因匹配，本轮 Recall 为 4/5（80%）。** 036 Carrot 和 173 Yield 在同一轮中恢复，018 ALP 与 101 Maia 继续命中。023 Chainge 的目标入口也有报警，但回答描述的是该入口的另一个已登记 finding。081 Decent 属于部署关系有待确认的条件项，单列为待核。[六项根因裁决](target-review.json) · [30 入口逐项结果](matrix.md)

| 判定口径 | 实验 86 | 实验 108 |
|---|---:|---:|
| 5 个直接目标中，登记入口收到报警 | 3/5（60%） | 5/5（100%） |
| 5 个直接目标中，回答说对该 finding 的授权关系和受影响资产或权限 | 2/5（40%） | 4/5（80%） |
| 条件项 081 | 输出截断 | 待核 |

实验 86 原报告将 023 的代理身份、指令选择和代理已有资金一起计为命中，留下的历史数字是 3/5。上表第二行以 registry 217 登记的两个独立根因为尺度，重新阅读两轮原答。023 V-1 涉及**持有人给代理的额度**和**持有人余额**。两轮原答都解释了**代理给外部目标的额度**和**代理余额**，本轮明确指出了登记项 `AC-ALLOWANCE-01` 的风险。两种额度的授予者和受影响的资产持有人均不同。按具体 finding 计数，两轮均漏掉 V-1，也不能把本轮 023 的报警直接判成误报。[冻结参考](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) · [86 原答](../86-full-detector-e2e/receipts/afe7d61197889190bc5c.json) · [108 原答](receipts/afe7d61197889190bc5c.json)

本轮覆盖实验 86 冻结的 11 个有候选项目、30 个入口，每个入口有一份独立的新模型回执。沿用实验 86 的提示词与 Luna High，输出上限由 4,000 提高到 16,000 tokens。28 个入口沿用原证据。036 复用归档证据包，含重建的 Pool 局部视图及该次授权操作被接受的历史观察，具体权限槽值仍未知。173 由 Task Builder 按模拟绑定自动带出 Pool 和继承实现，模型保留了持有人须有余额和有效额度的前提。两项回归验证了在相应证据条件下的命中，尚不能外推到新项目或纯源码效果。[输入和预算](manifest.json) · [证据交付记录](assembly.json) · [036 回执](receipts/e16a5a78f294440c343f.json) · [173 回执](receipts/d786e044647a8ae926a3.json)

30 份回执全部完成，10 个入口报警、11 个排除、9 个待核；相对实验 86 的原始裁决，共 7 个入口改变。4 个报警命中目标根因，1 个命中 023 的另一已登记根因。余下 5 个报警入口留作 Precision 复核，同一 finding 的多个入口还需去重。本轮仅评估 Recall。输入合计 84,225 tokens，输出合计 73,194 tokens。[机器可读计数](summary.json)

## 离线核验

在仓库根目录运行下列命令。第一条重新构建输入并比对冻结材料，第二条检查两轮的请求哈希、全部回执、根因参考文件与逐项裁决，再复算表格。均无需发送模型请求。

```sh
uv run --offline python experiments/108-forward-recall-retest/replay.py verify
uv run --offline python experiments/108-forward-recall-retest/score.py
```
