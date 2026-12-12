# 实验 376 · Q1 统一规格中性输入

R2 定向复验 3/3 案例报警。实派案例命中 42/42，联合主基准命中 47/47；376 快照另列 2 个编译暂挂项。此前 R1 为 39/42，主基准 44/47。C09 在 R2 的 astra 尝试拒答，采用 sol max 的 4 条路径计分。[R2 报告](REPORT.md) · [R1 归档](results/r1/REPORT.md) · [逐路径回执](results/eval_summary.json)

## 查看结果

在仓库根目录启动本地前端：

```sh
uv run --offline python -B experiments/376-q1-unified-blind-eval/serve.py --port 8765
```

默认视图为 47 个案例。顶部可切换到 376 的 44 个案例快照，查看分支、原件、源码和未计分原因。

复算原件并重新生成展示目录：

```sh
uv run --offline python -B experiments/376-q1-unified-blind-eval/evaluate.py
uv run --offline python -B experiments/376-q1-unified-blind-eval/report.py
```

## 样本和验证结果

数据清单的 `registry_version` 为 413，队列采用 r412 修订 5 的纳入范围。47 个可执行案例保留 3 个已有最新结果，本次 44 个包含使用新价格门槛简报的原生币支付对照。个案标识、部署资料、修订来源及输入指纹见[协调端清单](manifest.json)。

| 输入范围 | GT | 已登记修复 | 第三方对照 | 合计 |
|---|---:|---:|---:|---:|
| A · 仓库现有生产范围 | 12 | 6 | 11 | 29 |
| B · 明示外部边界或部署条件 | 13 | 1 | 0 | 14 |
| 优先复验原生币支付 | 0 | 0 | 1 | 1 |
| 合计 | 25 | 7 | 12 | 44 |

44/44 包通过官方禁词与文件结构检查。逐份还原登记文件、归档源单元或有原始哈希的历史快照，258 个包内 Solidity 文件与其来源逐字节一致。文件数包含不同包复用的源码。公开 ABI 和原始代码注释保留，隔离的是评估标签。

57 个完整编译组中，55 个在原始和中性源单元名下均成功生成编译输出，类型化 ABI 与方法选择器摘要相同。两个暂缓包的宿主共用一份登记原件，其第 197 行 `new uint256` 在两种命名下均报 `TypeError`。另外单独编译了两包的目标入口及全部导入依赖，两种命名均通过。待取到可核验的同版宿主后可另建输入版本。编译记录见清单的 `packages[].compile_receipts`；这些记录不代表已复现所有部署的链上运行时代码。

## 派发与复核

[派发清单](dispatch_plan.json)列出每个包的入口源行、分支、输出路径、校验命令及就绪状态。[共用简报](inputs/neutral_brief.md)与各包内的 `brief.md` 字节相同。B 档在 `state.json` 区分历史读数、部署假设及标准接口边界；依赖假设的模型结论只适用于对应场景。

每项使用全新上下文，仅挂载选定的输入目录为只读 `/input`，并提供独立的空 `/output` 与离线 Python 运行时。派发前从相同权限环境核验仓库、协调端清单、其他包和网络均不可见，固定模型版本与运行预算。任务全文和输出文件名见包内 `dispatch.txt`。收到模型后先保存原始字节及其指纹，再独立校验、求解。

在仓库根目录复核全部包和派发清单：

```sh
uv run --offline python -B experiments/376-q1-unified-blind-eval/verify.py
```

### R2 复核

三个既有输入包只读覆盖挂载 [R2 简报](inputs/neutral_brief_r2.md)。在 [models_r2/](models_r2/) 冻结交付原件，由 [模型指纹清单](results/r2_model_hashes.json) 核验。上面的 evaluate.py 命令逐包运行校验器、套件求解和逐路径求解，report.py 更新目录及结果指纹。原件的模型版本、effort 与无交付尝试以协调端回执为准。
