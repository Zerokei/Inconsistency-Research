# 实验 23 接续

实验已完成。最终入口为 [REPORT.md](REPORT.md)，机器裁决为 [evaluation/architecture-verdict-v1.json](evaluation/architecture-verdict-v1.json)，逐案及全部预算点保存在 [evaluation/feasibility-v1.json](evaluation/feasibility-v1.json)。

结论：静态分析适合作为完整事实索引，并可作为保留未过滤尾部的高召回排序器；v1 不支持将其作为不可逆硬过滤器。113/117 案可建立 call-connected oracle root；在这 113 案中，179/179 roots、1,374/1,374 typed obligations 与 64/64 跨边界案例均由完整事实库覆盖。最强专门通道 `effect_backward` 为 110/113，完整 portfolio 虽为 113/113，但候选项和证据量均超过无筛选入口全集，因此不构成有效过滤。

四个未映射案例已作冻结后源码复核：1 个跨编译单元 alias identity、2 个 virtual override dispatch、1 个 lifecycle constructor scope，均为通用图基础设施缺口，无专案修复。冻结主结果没有回写。

只读复核：

```sh
uv run --offline python experiments/23-static-screening-feasibility/tools/verify_saved_results.py
```

若开实验 24，先通用修复 alias、virtual dispatch 与 lifecycle entry，再实现“完整保守索引 + 多视图排序 + 基于项目规模/证据字节的 adaptive continuation + 按需 relation expansion”。不要继续把固定 Top-10 当作终止边界，也不要用当前 117 案声称 blind generalization。

