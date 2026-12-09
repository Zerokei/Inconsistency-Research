# 函数对权限判断的两个判据

沿用实验 210 的 state 组和 registry_version 247 的 17 对候选。每条回执分别保留两项判据、理由、证据位置和待证前提。两项都有结果后由本地规则计算综合报警。

| 判据 | 状态 |
|---|---|
| 给定对象与效果，A 是否缺少 B 的直接或等价保护 | 有差异、等价保护、实现待证 |
| 该项权限是否应约束 A 的具体操作 | 适用、不适用、政策待证 |

实现有差异且政策适用时计 confirmed；已证等价保护或政策不适用时计 refuted。其余计 unresolved。即使综合未报警，两个独立判据及证据仍可查看。实现差异不能直接计入漏洞 precision 或 GT 覆盖。判断适用需给出独立源码依据。注释掉的检查或同一账本键本身只能提示政策意图。

本轮为本地接口与计分逻辑验证。使用 `uv run --offline python experiments/213-pair-separate-criteria/review_pair.py verify` 核对冻结请求。用同脚本的 `request --pair N` 输出该对的模型请求；`grade --pair N` 从标准输入读取匹配请求 SHA 的本地回执，验证单元、行号和两个结论。定向检查为 `uv run --offline pytest -q experiments/213-pair-separate-criteria`。尚无新的模型回执，新版稳定性和覆盖率待测。

[冻结清单](manifest.json) · [判词要求](prompt.txt) · [请求和裁决](review_pair.py)
