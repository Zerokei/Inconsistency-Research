# 实验索引

每个编号目录保存一项研究的实现、输入、输出、评估及说明。共用代码放在 [_shared/](_shared/README.md)。原始语料与样本复核证据见 [datasets/](../datasets/README.md)。

| 编号 | 研究内容 | 保存状态 |
|---|---|---|
| [01](01-baseline/README.md) | 多模型访问控制检测基线 | 已保存；统计、漏报/误报分析及原始设计集中在本实验 |
| [02](02-astra-medium-pilot/README.md) | Astra Medium 试验 | 已保存；包括终态拒绝 |
| [03](03-astra-high-pilot/README.md) | Astra High 试验 | 已保存 |
| [04](04-astra-ultra-pilot/README.md) | Astra Ultra 及三种 effort 比较 | 已保存 |
| [05](05-source-rule-recovery/README.md) | 完整源码授权规则恢复 | 已保存；Ethena 前期规则探索位于 provenance/ |
| [06](06-graph-authorization/README.md) | 完整语义图推理 | 已保存；原始 Ethena 图与构建证据位于 provenance/ |
| [07](07-compact-graph/README.md) | 完整图的可逆精简编码 | 已保存 |
| [08](08-benddao-graph/README.md) | BendDAO AST、建图与独立检测 | 已保存 |
| [09](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/README.md) | 授权证明义务与通用基线比较 | 已完成现有 Astra 输出的补充裁决；两个父运行的中断/停止记录保留 |

## 实验 09 的有效入口

实验 09 顶层 README、manifest 和 CONTINUE 是早期父运行的历史记录；本次不覆盖它们。最新交付入口：

- [最终报告](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/REPORT.md)
- [最终状态与限制](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/CONTINUE.md)
- [离线复算说明](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/REPRODUCE.md)
- [与已保存历史基线的比较](09-authorization-obligations/comparisons/20261023-historical-baselines-v1/README.md)

研究裁决不回写用户分类库。固定版本只对其核验目标作为负例；未知、证据不足和范围排除不能当作正确拒报。

## 只读核验

在仓库根目录执行。所有命令只读取已保存结果，不运行模型：

```sh
uv run --offline python -m src.checkpoint
uv run --offline python experiments/05-source-rule-recovery/tools/verify.py
uv run --offline python experiments/06-graph-authorization/tools/verify.py
uv run --offline python experiments/07-compact-graph/tools/verify.py
uv run --offline python experiments/08-benddao-graph/tools/verify.py --manifest
uv run --offline python experiments/09-authorization-obligations/tools/verify_saved.py
uv run --offline pytest -q
```

实验 09 的入口在临时旧布局中执行原核验器，并读取保存的原版分类工具；现用工具的目录适配不被冒充为历史版本。核验依赖原先获取的源码归档，缺少时必须明确失败。新实验使用编号 10，保留独立的数据、配置、预算和暴露记录。
