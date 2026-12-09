# 实验59：ABR-3 Ambient-Origin Effect-Subject Detection

本实验把 Atomic Binding Replacement 扩展到 ABR-3，目标是恢复 Vader 登记源码中两种去重后的 origin 关系，同时保持三项约束：候选生成不读取 GT/报告/fixed，生产候选不做 GT 导航的 Top-K，语义判断只在静态关系与任务完整性门通过后运行。

通用静态命题不是“出现 `tx.origin` 即有漏洞”，而是：外部可达路径把环境继承的交易发起者绑定到敏感效果的地址主体槽；同一具体 consumer slot 又存在 caller-scoped 或显式 delegated 的合法邻近绑定；两种绑定可能在合约中转时分离。模型层必须判断中间 caller 是否能够选择效果参数、是否存在本次授权、直接 EOA 路径是否只是安全近邻，以及真实敏感效果是否可达。

Vader 三个登记案例共享同一份 buggy source。本实验只分析一份字节一致的代表源码，最终同时报告 2 个语义家族与 6 条登记 GT 记录，不把重复投影当作独立模式。

主要结果：

- `ambient_origin_effect_subject` lane 不做 Top-K，从 867 条旧式宽候选收敛为 4 条关系候选；
- 静态恢复 2/2 个目标家族，并投影到 6/6 条登记 GT 记录；
- `gpt-6-luna / high` 确认 USDV、VADER 两条目标关系，端到端为 2/2；
- Pools 路由差异被 refute；Synth 同形关系被 confirm，但只记为待独立复核的额外发现；
- USDV、VADER 两条合法近邻均被 refute，误报 0/2；
- 6/6 模型回合与 6/6 核心输出有效，无语义重采样。

详细结果、边界和逐候选解释见 [REPORT.md](REPORT.md)。

只读复核：

```bash
uv run --offline python experiments/59-abr3-origin-subject-detection/tools/build_static.py --check
uv run --offline python experiments/59-abr3-origin-subject-detection/tools/evaluate_static.py --check
uv run --offline python experiments/59-abr3-origin-subject-detection/tools/build_inputs.py --check
uv run --offline python experiments/59-abr3-origin-subject-detection/tools/adjudicate_and_evaluate.py --check
uv run --offline pytest -q experiments/59-abr3-origin-subject-detection/tests
```

这些命令不会调用模型。
