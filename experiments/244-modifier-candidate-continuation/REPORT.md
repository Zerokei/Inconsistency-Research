# 实验 244 · 遇到复杂 modifier 后继续搜索鉴权误拒候选

在 registry_version 252 的三个开发输入上，#100 和 #129 仍直接报，#128 仍为候选。#128 原有的两条 mint 入口现在都有从带参白名单到目标 guard 的条件路径。新增的是后续调用位置和待满足条件，新增候选根因数与新增直接报警数均为 0。

## 修改的判据

沿用[实验 241 的独立放行证据和严格见证](../241-authorization-false-rejection/REPORT.md)。对已有放行证据，增加一个只读 Solidity AST 的候选遍历。它独立处理每条保留的入口路径，跨过尚不能解释的 modifier 后继续记录后续调用点、分支和显式前置检查。记录 modifier 源位置、实参和待验证状态。待查的 guard 位于 modifier 内时，遍历进入该 modifier。能从定义直接认定函数体无法运行的情形（如占位符前无条件 revert）截断该条路径。

若前缀由无 else 的 if 组成且下一条为单一顶层占位符，提取所有条件为假时落到占位符的充分分支。这个条件只描述控制流；实参求值、谓词求值及所有前提在同一状态下的可满足性仍须证明。未归约的 modifier 可以包含权限检查、外部调用或状态写入。条件遍历不推导其效果，也不产生直接报警。

## #128 的实际回执

| 入口 | 越过白名单后自动记录的部分条件 | 终点 |
|---|---|---|
| mintToken | 白名单截止时间已过，付款满足 mintPrice，本代铸造计数达到上限 | 经换代回调到达 EntropyGenerator 的 onlyOwner 源位置 |
| mintWithBudget | 白名单截止时间已过，循环要求预算足够且 _tokenIds 小于上限，本代铸造计数达到上限 | 同一 guard，两个计数条件的联合可满足性待证 |

结构遍历可在 Merkle 校验无法解释时继续。它自动识别到的具体分支是 `block.timestamp <= whitelistEndTime` 为假。同一轮中未生成一份能从入口执行到目标的具体业务状态；两条记录均为条件路径。此前 forge 分支受未绑定的 IEntityForging 限制。[逐步回执](results.json)

## 复核

从本目录运行以下命令。第一条重算三个匿名源码包，比对已存回执；加 `--write` 才会重建结果。第二条运行带参 modifier 对照，覆盖不可解析的检查、条件放行、无条件拒绝、目标 guard 位于 modifier 内，并复核 #128 的 owner 等于 NFT 时排除。代码依赖同仓库冻结的实验 241 及其本地编译器，输入与哈希见[清单](manifest.json)。

```sh
uv run --offline python run.py
uv run --offline python check.py
```

按三个既定根因计，TP 2、Other_TP 0、FP 0、FN 1，其中一个 FN 保留为候选。这里检验的是候选追踪行为。遍历沿用 241 的静态调用边和每个入口至目标函数的代表路径，对任意 Solidity 控制流的完备性、留出集效果和全库误报均未测。
