# 双判据函数对终审的单轮回测

在 registry 247 的 17 对冻结候选上运行实验 213 的双判据，按实验 207 的独立裁决计分，与实验 210 的 state 组同输入比较。

## 结果

17 次请求均收到独立回执，15 份通过双判据及源码引用校验，2 份在 8,000 输出 token 上限处截断。综合报警 2 TP、0 FP、0 Other_TP，四个可达 GT 实际命中 INIT #89 和 Maia #97，2 FN。对级 precision 为 2/2，可达 GT 根因 recall 为 2/4。与 210 state 的单次结果相比，少确认 Centrifuge #7，yAxis #171 继续未命中。开发案例外 6 对均有效，4 对否决、2 对未决，零报警且无新增 GT。两组为单次观测。

| 实现判断 \ 政策判断 | 适用 | 待证 | 不适用 |
|---|---:|---:|---:|
| 有差异 | 2 | 6 | 4 |
| 等价保护 | 0 | 0 | 0 |
| 实现待证 | 1 | 2 | 0 |

Centrifuge 的 mint ← redeem 确认实现差异，政策待证；mint ← withdraw 两项都待证。两条 deposit 配对都是截断回执，未获得有效结论。yAxis 的 removeStrategy、addStrategy 相对 reorderStrategies 均确认差异，vault 准入的业务适用性均待证。Wildcat 的目标市场条件被判适用，但实现是否已通过已有记录间接限制目标为待证。结果采用原始判词。

[逐对结论、理由与旧版对照](results.json) · [可达 GT、分组统计](scores.json) · [原始回执](receipts/)

每对最多提交一次，共 17 份。判据、请求 SHA 和输出格式沿用 213 的冻结清单。输入与 210 的 state 组完全相同，变化仅在终审提示和输出结构。原版同队列为 3 TP、0 FP，覆盖四个可达开发 GT 中的三个。新旧对照只衡量一次运行，重复性另计。

在仓库根目录运行 `uv run --offline python experiments/214-pair-split-evaluation/evaluate.py verify` 可只读核验请求、回执和分组计分。[运行清单](manifest.json) · [评分依据](../207-pair-taint/judgments.json)
