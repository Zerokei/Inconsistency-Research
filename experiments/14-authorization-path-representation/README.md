# 实验 14：统一授权路径描述的表达与源码恢复验证

本实验验证一套不依赖 DeFi 逻辑分类的统一授权描述：

> 谁，凭什么授权依据，在什么状态与调用上下文中，通过哪些跨合约/跨文件调用帧，对哪个受保护对象造成什么效果；实现中的实际关系在哪里偏离预期关系。

实验只验证三件事：统一 Schema 是否足以表达现有 GT、模型能否仅从登记 buggy Solidity 恢复该描述、合法近邻能否被区分。它不实现正式 Detector，不修改 GT、数据分类、实验 12/13 或网页。

## 最终结果

- `authorization-path-v1` 完整表达 26/26 个 Oracle、28 条原子命题，无专案字段：通过。
- `gpt-6-luna / high` 冻结验证严格恢复 3/18，遗漏 12，unknown 3：未达到 15/18。
- 跨文件/跨合约子集恢复 3/8（37.5%）：未达到 80%。
- 12 个固定合法对照误报 0：通过。
- 整体验收：失败。

完整解释、逐案矩阵和与五类表示的对照见 [REPORT.md](REPORT.md)。

## 冻结协议

- 数据 registry 202；数据 manifest SHA-256 为 `4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a`。
- 验证冻结记录 SHA-256 为 `12661ac58f00ca1da67554d3cc34745c1c14196fe9c8234726735b0b82716170`。
- 最终协议：`luna-high-v6`，模型 `gpt-6-luna`，reasoning effort `high`。
- 模型输入只含登记 buggy Solidity、范围、中性源码轮廓和确定性 call-site index。
- 工具关闭、单并发、零自动语义重试；18 条冻结验证各运行一次，0 retry。
- 模型输出 wire v3，经确定性展开为 canonical `authorization-path-v1`。

验证前冻结内容位于 `evaluation/frozen/`。历史 Sol/Max、Luna/Max 和 Luna/High v3–v5 尝试全部保留在 `results/raw/` 与 `evaluation/protocol-history/`，不计入验证得分。

## 目录

- `inputs/`：26 条中性源码输入与 call-site index。
- `prompts/`：历史与最终 recovery prompt。
- `requests/`：各协议版本的确定性请求。
- `results/raw/`：模型事件、输出、usage、错误和哈希。
- `evaluation/frozen/oracles/`：双遍人工 Oracle。
- `evaluation/adjudication-v1.json`：严格匹配人工裁决。
- `evaluation/results/scorecard-v1.json`：离线复算结果。
- `tools/`：准备、Schema、运行、冻结、评分与核验工具。

## 只读核验

在仓库根目录运行；不会调用模型或网络：

```sh
uv run --offline python experiments/14-authorization-path-representation/tools/verify.py
uv run --offline pytest -q experiments/14-authorization-path-representation/tests
```

评分脚本当前要求传入绝对 adjudication 路径；已保存 scorecard 无需为普通核验重新生成。

