# 实验 33 接续

## 当前状态

- v3 已冻结为六案快速循环与两案 checkpoint；
- 快速循环：RabbitHole、Basin、Ethena、Vader、BendDAO、MIMO；
- checkpoint：Olas、Wildcat；
- Basin、Ethena、Vader、BendDAO、Olas、Wildcat 是绑定 ACTaint 评估的 FN；RabbitHole 是 TP 控制案；MIMO 不据该绑定基线断言 ACTaint 状态；
- Holograph 已移动到条件性框架扩展专项，不进入首轮确认漏洞指标；
- TIME/ERC2771 保留在高级 caller-context 专项；
- v1/v2 选择快照保留，不回写历史实验；
- 历史实验未回写；
- 0 模型调用，0 新 token，用量预算仍为 0。

## 下一步

先为六个快速循环案例建立首轮 Detector 的零模型开发材料：

1. 逐案冻结入口、授权缺陷、敏感效果和必要前提；
2. 为每案选择至少一个最强合法近邻，防止只提高 recall 而牺牲 precision；
3. 抽取六案共用的候选接口，避免专案 prompt 或 finding 名称进入检测输入；
4. 快速循环达到预设门槛后，再审计 Olas 的环境前提和 Wildcat 的缺失路径证明；
5. 先做静态候选与任务规模审计，再申请 Luna High 的小额运行预算。
