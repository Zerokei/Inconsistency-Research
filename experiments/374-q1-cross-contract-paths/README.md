# Q1 跨合约执行流

本实验复用 372 的单路径图求解器。可选的 `execution_context` 用于描述一次外部入口调用中的帧、带来源的部署读数和证据归属。未提供该字段的案例沿用原来的图表示与 Web 接口。样本选择、固定输入指纹及评估单位见[实验清单](manifest.json)。

| 阶段 | 材料与边界 |
|---|---|
| 1 · 接口 | 在合成的双文件示例上检验调用身份、三值读数、名单开闭、授权与目标效果绑定，以及前端重算。初始阶段不提交所选案例的模型。 |
| 2 · 独立建模 | 独立上下文交付了 `models/cc01_paths.json`。中性源码与部署材料位于 `inputs/cc01/`，独立简报单独交付，其 SHA-256 及输入包指纹登记在实验清单中。 |
| 3 · 套件 | 已将新模型与原有 48 项合并至 `results/combined_suite.json`；保留单项版本、来源和原始判定。 |

从仓库根目录运行接口与兼容性检查。

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline pytest -q experiments/372-q1-minimal-auth-graph/tests experiments/374-q1-cross-contract-paths
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -m q1_graph suite experiments/372-q1-minimal-auth-graph/cases/q1_suite.json --strict
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -m q1_graph suite experiments/373-q1-blind-astra-eval/results/blind_suite.json
```

接口使用显式声明的单场景、单路径。最外层 U 沿用 372 的用户节点语义，与各个已登记的合约实例区分。已知的入口与子调用需逐次登记；存在多条可提交路径时分别建模。条件读取按该点有效的部署假设解释。路径内改写的存储需分开描述其读数或保留未决，接口不推导任意 EVM 状态更新。开放名单的未列键及未知标量在可行赋值中保留，求解结果依赖所给场景。函数视图中的源码位置仅供核对。独立样本的模型质量及项目级覆盖在后续阶段另行验证。

接口阶段 247 项原有测试和 17 项跨帧测试通过。原 23 项套件的判定均符合预期，原 48 项套件维持其冻结的 43 项预期吻合。逐案例 Web 响应序列化后与修改前的 SHA-256 一致，包含图、判定、渲染及双视图数据。Chrome 实测 48 项均可切换源码双视图；中性双文件用例的名单开关可往返重算。

## 独立模型的求解与展示

[联合前端套件](results/combined_suite.json)共有 53 条记录。前 48 条保持实验 373 的输入与期望，43 条符合原预期；后 5 条逐对象保留[独立上下文提交的 JSON](models/cc01_paths.json)，没有预期标签，均标注为 `incomplete`。网页分别呈现抽取状态和已编码部分的求解结果。原件指出，场景缺少已部署代币实现的绑定、实际余额和额度等信息，因此这些结果限于已声明的条件性资金边。

| 路径 | 入口 | 帧数 | 默认闭合 | 改为开放 |
|---|---|---:|---|---|
| cc01_p001 | `FlashGovernanceArbiter.assertGovernanceApproved` | 1 | `PATH_INFEASIBLE` | `SUSPICIOUS` |
| cc01_p002 | `Limbo.disableProtocol` | 4 | `SAFE` | `SAFE` |
| cc01_p003 | `Limbo.attemptToTargetAPY` | 6 | `SAFE` | `SAFE` |
| cc01_p004 | `Limbo.adjustSoul` | 10 | `SAFE` | `SAFE` |
| cc01_p005 | `Limbo.configureCrossingParameters` | 11 | `SAFE` | `SAFE` |

每条原始路径都登记了一条条件性资金边。p001 的备注称默认场景没有实际发生的扣款；其原始 JSON 中的资金边在默认约束下为 `EDGE_INFEASIBLE`。关闭名单闭合性后，未列成员的读数成为未知，求解器找到一个未覆盖的可行赋值。这个开关用于比较部署假设。p002–p005 的对应边在两种设置下都由本人出资规则 R0 覆盖。p001 的双视图定位到一个源码文件，其余四条各涉及四个源码文件。

从仓库根目录启动前端，访问 `http://127.0.0.1:8765`。新增项的“盲抽原件 (.json)”保留初始对象，名单开关只影响当前编辑副本。

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -m q1_graph serve --suite experiments/374-q1-cross-contract-paths/results/combined_suite.json --host 127.0.0.1 --port 8765
```

| 交付文件 | SHA-256 |
|---|---|
| [cc01_paths.json](models/cc01_paths.json) | `0e82253dc331b30f7e2830cfd3f25bd476b168ae5d09ef33135f99613059f231` |
| [combined_suite.json](results/combined_suite.json) | `4185ed6655b9da1fdec7eb5a941af3a812fb0266220a4a1d3772da23b2eb1c64` |

合入后 266 项定向测试通过。冻结的 48 条 Web 响应整体指纹与接口变更前一致。Chrome 检查了 53 项双视图、5 个原始 JSON 和 5 次名单开关往返；新增路径在 1440、1100、390 像素宽度下均未出现页面异常或页面、主面板横向溢出。

根目录回归另计：387 项通过，2 项沿用接口阶段的数据归档失败。TraitForge 的历史 `integrity.json` 缺失，PoolTogether 的元数据与冻结指纹不符。
