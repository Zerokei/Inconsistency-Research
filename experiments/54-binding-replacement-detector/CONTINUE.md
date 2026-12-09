# 接续

实验 54 已完成 binding replacement 的零模型静态路径。当前 relation index、Claim、Oracle 与 candidate evaluation 视为静态 v1 快照；后续不要通过改 Oracle 或删除未命中候选来提高指标。

## 已完成

- 复用并哈希绑定实验 53 的五项目 IR v4 与 principal-slot index；
- 冻结 `replace` 范围，显式排除 `missing`、`extra`；
- Ethena M-01 从实验分母延期但未移出 GT；
- 实现三种载体恢复算法和统一原子 Claim；
- BR-0 2/2、BR-1 累计 5/5 tuple 恢复；
- 184 条候选，单项目最大 70，无 Top-K、无 overflow；
- 8 项定向测试和全部确定性 `--check` 通过；
- 0 模型调用。

## 下一步入口

若继续语义验证，应在不重写静态 v1 的前提下：

1. 为原子 Claim 构造不含 GT 身份的源码/IR evidence task；
2. 先在五个已知开发目标上冻结一个小型 Luna High smoke，明确这是 Oracle-selected development，不冒称自动任务组织；
3. Taint 必须分别裁决主体可分离性、实际授权结果、预期政策与最强合法解释；
4. 通过后再加合法近邻和未见项目，测量 precision 与 task organization；
5. `missing/extra` 另开版本，不混入 binding replacement v1。

不要直接把 5/5 candidate gate 报告为漏洞检出率，也不要为了降低 184 条候选而恢复 producer 排序或表达式同名合并。
