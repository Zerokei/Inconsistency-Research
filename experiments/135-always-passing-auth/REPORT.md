# 实验 135 · Detector A 鉴权恒放行

在 registry 235 的 117 个纳入案例上，按实验 119 的生产源码口径运行 99 个包、160 份源码，全部取得 AST。**9 个包产生 13 个候选，均实际派发 Taint。四个已知开发 GT 全部进入队列，四个均由有效答复按登记根因命中。** 这 4 项原先均无七家族确认命中。单独与此前七家族并集合并，同一冻结分母上从 91/165 到 95/165。此处的召回只针对预先列出的四项。[冻结清单](manifest.json) · [逐项结果](score.json) · [原七家族覆盖](../114-counterparty-pairing-gt-scope/REPORT.md)

| 开发 GT | 进入 Taint 的位置 | 请求数 | 有效确认 | 按根因 |
|---|---|---:|---:|---|
| Curves H-05 | Security.onlyOwner、Security.onlyManager | 2 | 2 | 同一 GT 计 1。定位比较被丢弃及角色、配置或记账效果。 |
| RabbitHole H-01 | Receipt.onlyMinter、Tickets.onlyMinter | 2 | 1 | Receipt 确认铸造权限失效。Tickets 答复回显了错误的任务 ID，按预定规则记为无效。 |
| Lybra H3 | Configurator.onlyRole、Configurator.checkRole | 2 | 1 | checkRole 确认治理角色查询正常返回时仍放行配置写入。onlyRole 对实际治理实现绑定与辅助函数行为保留未决。 |
| Gro H-03 | Controller.distributeStrategyGainLoss 中的 require | 1 | 1 | Z3 证明索引析取的拒绝条件不可满足，Taint 确认它无法约束应由登记金库提交的盈亏记账。 |

其余 6 个候选中，3 个数值断言被 Taint 排除，3 个未决。全队列为 5 份有效确认、3 份排除、4 份未决、1 份无效。5 份有效确认归并为 4 个 TP，已发出的有效确认中没有 Other_TP 或 FP，四项开发 GT 中 FN 为 0。队列尚有未决和无效答复，且这四个 GT 参与了设计。这里没有得出留出项目 Precision 或通用 Recall。原始回执、源证据和逐条判分可核查。[候选与证据](candidates.json.gz) · [逐份 Taint 裁决](taint-results.json) · [按根因复核](adjudication.json)

## 筛选与工作量

| 检查 | 全库枚举 | 进入队列 |
|---|---:|---:|
| modifier 声明 | 482 | 7 份含独立身份表达式或涉及调用者的布尔返回值被丢弃的候选 |
| require、if 带直接 revert 的分支 | 4,354、1,188 | 6 份拒绝条件由 Z3 证明不可满足的候选，本轮均来自 require |
| 合计 | 同一 modifier 内的显式门禁也参与第二行枚举 | **13 份，各做一次裁决** |

同一包中，同一个 modifier 的多个使用点进入一份任务；普通函数按单个显式检查位置计数。GT 归属使用稳定登记身份和源码区间，Curves H-04 与 H-05 的源文件字节相同，按 H-05 的修饰器根因匹配。沿用 119 对同源副本、依赖段和两个归档源码的处置，2 份重建源码和 2 份复现源码均在生产口径以外。

显式检查统一求解局部前提与拒绝条件。require 取谓词的否定，回滚分支按对应极性取谓词。对受支持的纯表达式使用 Solidity 整数位宽、符号和常量，分别查询不带前提及带局部前提的拒绝可满足性。到达条件只是局部近似；完整入口的回滚、辅助函数和业务效果由 Taint 复核。5,542 个显式检查中，1,612 个能在本版 SMT 片段中表示，3,930 个表达式未编码。不能编码的检查保留在统计中。此版不对任意外部调用、循环、不透明的状态访问或全部 modifier 控制流作完备证明。对丢弃结果的结构候选，函数名、实参数量和可见的布尔返回声明仅供筛选，是否自行回滚及实际绑定须另核对。[筛选器](detector.cjs) · [SMT 编码](proof.cjs)

TaskBuilder 输入来自登记 AST、目标函数或修饰器、相关使用点、可能的辅助实现和状态读写。按中性文件别名和证据 ID 送审。候选提取和数据组装均不读取目标列表；四项 GT 的命中在独立评估端按源码哈希、行号和实际答复核对。Taint 使用 gpt-6-luna、high、单轮、无工具、store=false。一次 DNS 失败发生在首份请求送达服务前，按相同请求重试并保留失败记录。没有按语义重试。[提示词](prompt.txt) · [请求摘要](lock.json) · [回执](receipts/)

## 核验与重建

从仓库根目录执行。需要本地锁定的 solcjs 版本和 Z3（本次为 4.15.1）。

- 定向对照：`node --test experiments/135-always-passing-auth/detector.test.cjs`。
- 只读离线重放：`uv run --offline python experiments/135-always-passing-auth/taint.py verify` 检查实现和请求摘要，并从原始回执读取答复。
- 只读计分：`node experiments/135-always-passing-auth/evaluate.cjs` 核对四个 GT 的登记身份、原始源码、七处锚点、回执摘要和人工根因归属，输出应等于 score.json。
- 源码重建：`node experiments/135-always-passing-auth/build.cjs --out /tmp/guard-rebuild.json.gz` 将全库结果写入一个新的文件。解压内容可与 candidates.json.gz 比较。
