# 实验接续

当前检查点：实验 01–08 均已完成。最近的实验是 **08 BendDAO 三步检测**：AST 提取事实、确定性建图及一次 GPT-6-Astra / Medium 独立检测；I1 对应 H-07，I2/I3 对应 H-02 及其赎回变体，合并为 2 个问题，未发现明确 FP。实际输入 774,597 tokens，成本仍明显高于直接源码。实验 07 保留 Ethena 完整图精简编码，实验 06 保留完整图调用，实验 05 保留完整源码输入结果，实验 04 保留原有 11 个配对审计、15 个 GT 漏洞的 Ultra / High / Medium 三方比较。切换设备后先验证已有结果，再开展下一轮实验。

## 在新设备上开始

在仓库根目录执行：

```sh
uv sync --locked
uv run --locked python -m src.checkpoint
```

第二条命令验证实验 01–04，不需要模型登录：按冻结文件清单重建输入，验证请求、缓存身份、输出哈希和评估证据，在临时目录重建评分，并检查实验 04 保存的历史文件哈希。不会重写实验目录或调用模型。安装和完整离线测试可统一运行 `sh tools/cloud_setup.sh`。实验 05–08 使用各自的只读校验：

```sh
uv run --offline python experiments/05-source-rule-recovery/tools/verify.py
uv run --offline python experiments/06-graph-authorization/tools/verify.py
uv run --offline python experiments/07-compact-graph/tools/verify.py
uv run --offline python experiments/08-benddao-graph/tools/verify.py --manifest
```

| 实验 | 已保存状态 | 详情 |
|---|---|---|
| 01 Baseline | 130 个审计，3 个检测模型，lenient / strict 评分 | [接续说明](experiments/01-baseline/CONTINUE.md) |
| 02 Astra Medium | 11 份有效检测、1 次保留的拒绝、12 份评估响应 | [接续说明](experiments/02-astra-medium-pilot/CONTINUE.md) |
| 03 Astra High | 11 份检测、11 份评估响应 | [接续说明](experiments/03-astra-high-pilot/CONTINUE.md) |
| 04 Astra Ultra | 11 份检测、11 份评估响应，三方比较完成 | [接续说明](experiments/04-astra-ultra-pilot/CONTINUE.md) |
| 05 Source Rule Recovery | 1 次完整源码输入；目标规则作为候选恢复，保留意图不确定性；无工具、无重试 | [接续说明](experiments/05-source-rule-recovery/CONTINUE.md) |
| 06 Graph Authorization | 1 次完整语义图推理；目标规则与候选路径恢复，18 处图关系核对；保留首次推理前传输失败 | [接续说明](experiments/06-graph-authorization/CONTINUE.md) |
| 07 Compact Graph | 无筛选可逆压缩；完整请求输入 466137 → 122180 tokens；同样两个候选，42 处关系核对；保留原图与旧结果 | [接续说明](experiments/07-compact-graph/CONTINUE.md) |
| 08 BendDAO Graph | 静态 AST 提取、facts 建图、独立检测；I1=H-07，I2/I3=H-02 两条路径；27 项关系核对，7 项定向测试 | [接续说明](experiments/08-benddao-graph/CONTINUE.md) |

## 下一步

先阅读实验 08 的 `results/assessment.md` 与原始输出 R1–R7/I1–I3，全部路径和不确定性均保留。本地 BendDAO GT 编号误标已在实验内记录，没有改动冻结数据集。Ethena 精简图对照见实验 07，完整图见实验 06，完整源码见实验 05。历史检测比较仍见实验 04 的 `results/eval/pilot_summary.md`、`verdict_transitions.md` 和人工复核记录。当前没有待补跑的正常请求。新实验从 `09-<slug>` 开始，按根目录 `AGENTS.md` 建立 manifest 与 README。实验 08 精简图仍为直接源码的 14.5 倍，下一步可研究不依赖漏洞标签的结构合并和模块化输入；未做等 token 预算质量比较、去源码/关系消融或稳定性评估。不能据单次结果证明图关系的独立贡献或通用覆盖率。

实验 02–04 保留 ChatGPT 订阅登录的 `codex exec` 后端。原始记录的 CLI 版本为 **0.160.0**，检测模型为 `gpt-6-astra`，judge 为 Medium；Ultra 检测启用 delegation。新机器的 CLI、可用模型和登录须另行验证，使用其他版本运行时应记录版本差异。迁移验收只使用保存结果。

本地曾新增 `Minter.reconstructed.sol`，不属于冻结样本。检查命令会列出冻结清单外的 Solidity 文件；它们不进入历史输入验证。默认检测入口仍检查完整当前输入哈希，新增文件会使它拒绝按旧配置重新推理。历史结果接续使用保存的请求，新增源码研究应另建实验。

## 保存下一次检查点

每轮工作结束，把代码、manifest、sample、requests、responses、results 和接续说明作为同一检查点提交。记录完成项、待处理项、下一条命令和运行环境。提交前检查 `git status`，避免漏掉未跟踪的研究文件；密钥及登录凭据通过运行环境单独配置。

Cloud 的环境状态与每个任务的文件状态分别保存。继续工作时重开原云任务；重要结果定期推送到 GitHub。配置步骤见 [Codex Cloud 接入](docs/codex-cloud.md)。
