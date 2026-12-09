# 账户写入的语义裁决与 caller 影响证据

在实验 364 的四份配置上重新编译，五族合开，以冻结回执离线运行 `--semantic-first`，按同一入口、源码位置、效果、决定类型及操作数对照五个预选入口。源码来自 registry_version 412、修订 2。新增模型请求为零。[输入、源码指纹与范围](manifest.json)

| 入口 | dev20 → dev21 报警 | 同一根因或误报的结果 |
|---|---:|---|
| P404NFT 四参数 `safeTransferFrom` | 5 → 4 | L129 原回执为 `no`，本版不再生成增记 D。L97 的枚举写入原回执为 `yes`，继续报警。 |
| Reward 的两份 `setReward` 源码 | 2 → 2 | #31 在两处均保留增记报警。 |
| StaxLPStaking 的 `migrateStake` | 2 → 2 | #72 的 L131 增记保留，L272 的另一条报警也保留。 |
| Pools 的 `lockUnits` | 2 → 2 | #133 的 L180 扣减与 L181 收方转记均保留。 |

在这些入口，原有 5 条同根因报警均保留，1 条已知 FP 消失，共 11 → 10 条。P404NFT 的入口 IR 仍有截断提示，五个所选入口的写入与守卫首问回执均有效。该回归检验了模型回答和静态判定冲突时的行为，样本来自同一轮开发和既有对照，未测全库 precision 或 recall。[逐入口结果](results.json) · [源码事实、模型回执位置与匿名图](panel.json.gz)

从仓库根运行 `uv run --offline python experiments/365-semantic-write-decisions/verify.py` 可只读核验[Scanner 快照](scanner.tar.gz)、面板指纹、逐图求解结果、完整报警差异与三个 GT。开发时用 `PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_semantic_first.py` 检查肯定、否定、缺回执、缺上下文及转记只有一端获肯定时的行为。逐项基线取自[实验 364 面板](../364-owner-and-payment/panel.json.gz)。
