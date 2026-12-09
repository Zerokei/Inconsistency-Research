# 实验 31：原子授权关系任务拆分

## 研究问题

实验 30 的项目级 caller-context 闭包已经包含 4/4 必要关系证据，但 Luna High 只严格命中 1/4。本实验不调用模型，只回答：

1. 能否用不读取 GT 的通用规则，把项目级闭包拆成可逐项核对的 consumer/effect 原子关系；
2. 每个项目会生成多少 relation atom，以及共享源码打包后需要多少 Luna packet；
3. 原子化后是否仍保留四个 development finding 的完整关系证据；
4. 相比实验 30 的四个大任务，渲染数据量和重复源码如何变化。

四个样本均已暴露，只用于开发与计数，不构成 fresh holdout 或 Detector recall。

## 运行边界

- 生产 atomizer 只读取实验 30 v3 的中性源码闭包和实验 26 静态事实；
- GT requirements 只在 atom 与 packet 生成完成后用于离线覆盖审计；
- 不读取 fixed、报告、分类或 finding 描述；
- 不调用 Luna 或其他模型。

## 当前结果

第一版直接做 principal/effect 组合，生成 180 个 atom、47 个 packet，证明该边界不可用。v2 改为按静态关系域聚合：28 个 atom 被打包为 10 个未来 Luna 任务，四条已暴露 development relation 均能在单个 atom 和单个 packet 内完整表达。

详细计数、项目源码规模、逐项目结果与限制见 [REPORT.md](REPORT.md)，机器可读规模快照见 [results/project-size-v1.json](results/project-size-v1.json)，接续入口见 [CONTINUE.md](CONTINUE.md)。

离线复核：

```sh
uv run --offline python experiments/31-atomic-authorization-relations/tools/evaluate_v2.py
uv run --offline python experiments/31-atomic-authorization-relations/tools/measure_projects.py
uv run --offline pytest -q experiments/31-atomic-authorization-relations/tests
```

