# 实验 15：第二层控制路径事实原型

状态：实现与 13 条 development 验证完成。13/13 提取成功，98/98 事实锚点通过，两次完整运行 13/13 逐字节一致；本轮模型调用为 0。

本实验现在回答一个更窄、也更基础的问题：在不判断漏洞、不恢复 expected authorization 的前提下，能否用静态分析稳定地恢复授权路径判断所需的代码事实，并把大项目上下文压缩成有界、可追溯的 capsule。

最终报告见 [development/REPORT.md](development/REPORT.md)。早期 `authorization-path-v2` 语义设计保留为历史草案，见 [AUTHORIZATION-PATH-V2-DRAFT.md](AUTHORIZATION-PATH-V2-DRAFT.md)；它不再是本轮实现接口。

## 分层边界

当前系统把后续检测拆成三层：

1. **紧凑全局索引**：保存全部函数的稳定身份、源码位置、可见性、入口属性和 caller principal，不展开全部路径。
2. **控制路径事实层（本实验）**：围绕指定 focus/effect 按需恢复函数摘要、调用边、caller/callee 上下文、参数与状态绑定、实际 guard、effect、生命周期事实和 unresolved。
3. **授权语义层（未实现）**：根据事实判断谁本应有权执行、expected authorization 是什么、实际关系是否构成 escape/blocked。

第二层不得包含：

- expected authorization；
- `escape` / `blocked` 漏洞方向；
- 漏洞成立、风险等级或修复结论；
- GT、报告、fixed 源码或人工分类。

可选 AI annotation 使用独立 Schema，只能给已有稳定节点加角色标签、效果分组、路径摘要或 unresolved 说明；不能新增或修改 guard、effect、call edge 和源码事实。

## 实现

核心入口：

- `schemas/control-path-facts-v1.schema.json`：静态事实 Schema；
- `schemas/control-path-annotation-v1.schema.json`：可选、不可变事实上的 annotation Schema；
- `tools/extract_control_path_facts.py`：Slither 事实提取、紧凑索引和 demand-driven 切片；
- `tools/materialize_capsule.py`：把 facts 中的某个 capsule 投影成独立有界输入；
- `tools/run_development.py`：固定环境下运行 13 条 development；
- `tools/verify_development_facts.py`：逐案源码事实锚点检查；
- `tools/compare_development_runs.py`：双跑逐字节比较；
- `tools/verify_smoke.py`：`approveToken` 与 `Unlock` 核心结构检查；
- `tools/summarize_development.py`：生成机器统计与最终报告。
- `tools/verify_saved_results.py`：核对 manifest、全部保存哈希、事实 Schema 与终态指标。

所有节点使用内容稳定 ID，并带精确源码字节/行位置。跨函数调用显式记录 caller-context 是否保持、实际参数到 formal parameter 的绑定、动态分派候选与缺失部署事实。切片按 focus-local backward closure 优先保留关键绑定链，再做全局有界展开；命中上限时必须在 `omissions` 与 `unresolved` 中记账。

## 固定输入

开发集为 sample-27 至 sample-39，共 13 条。`development/focus-catalog-v1.json` 只给出待构建 capsule 的函数身份，不含 finding 标题、漏洞描述、预期授权或裁决，因此是 development 导航信息，不是未来 Detector 输入。

- 11 个样本使用实验 11 的冻结源码目录；
- sample-28 使用当前登记源码的精确字节集合；
- sample-39 使用当前登记的 Gro 源码，因为数据集已移除 mock，不能冒充实验 11 的旧冻结目录；
- sample-32 含两个编译单元和两个 focus capsule，其余样本各一个。

每个 plan 固定源码树、入口、target scope、精确 solc-js 版本与 `soljson.js` SHA-256。环境固定为 Python 3.12、Slither 0.11.3、crytic-compile 0.3.11 和 jsonschema 4.25.1，见 [environment/README.md](environment/README.md)。

## 结果

- 编译与提取：13/13；
- development 事实锚点：98/98，样本 13/13；
- 双跑逐字节稳定性：facts 13/13、materialized capsules 13/13；
- smoke：2/2；
- 模型调用：0；
- capsule：14 个，其中 8 complete、6 truncated；所有截断均显式记录。

这里验证的是“已知 development 样本的关键代码事实能够被稳定表示”，不是 Detector Recall，也不是统一授权表示已经完成。尤其是 deployment binding、dynamic dispatch、assembly 和 low-level target 可以正确停在 unresolved，而不是由静态层猜测。

结果入口：

- [最终报告](development/REPORT.md)
- [机器汇总](development/evaluation/summary-v1.json)
- [事实覆盖](development/evaluation/fact-coverage-v1.json)
- [字节稳定性](development/evaluation/byte-stability-v1.json)
- [smoke](development/evaluation/smoke-v1.json)
- [运行索引](development/results/control-path-facts-v1/run-index.json)

## 复现

先按 [固定环境说明](environment/README.md)安装 Python 与 solc-js 依赖。在仓库根目录运行：

```bash
UV_PROJECT_ENVIRONMENT=/private/tmp/exp15-control-path-venv \
uv run --project experiments/15-authorization-path-representation-v2/environment \
  --frozen --offline python \
  experiments/15-authorization-path-representation-v2/tools/run_development.py \
  --solcjs-root experiments/15-authorization-path-representation-v2/environment/solcjs \
  --jobs 2
```

第二次运行写到新目录，再用 `compare_development_runs.py` 比较；随后运行 `verify_development_facts.py` 与 `verify_smoke.py`。完整参数和最终输入哈希均保存在 `development/evaluation/summary-v1.json`。

保存结果的只读总核验入口：

```bash
UV_PROJECT_ENVIRONMENT=/private/tmp/exp15-control-path-venv \
uv run --project experiments/15-authorization-path-representation-v2/environment \
  --frozen --offline python \
  experiments/15-authorization-path-representation-v2/tools/verify_saved_results.py
```

## 当前结论与下一步

本原型吸收 ACTaint 的 Slither 静态前端与 dataflow 经验，但把静态事实恢复和漏洞语义判断拆开：全局信息留在紧凑索引中，详细路径按需、有界展开，不枚举全部路径，也不让 AI 改写事实。

下一步应在不修改 v1 事实语义的前提下验证自动 effect 选点与跨 focus 排序，然后由独立第三层恢复 expected authorization。只有第三层完成并使用统一 GT 评估后，才可以与 ACTaint 比较检测效果。

本实验未修改数据集、GT、分类、实验 10/11/14 或网页。
