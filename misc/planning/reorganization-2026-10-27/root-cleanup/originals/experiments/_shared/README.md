# 共用实验代码

- `src/detection/`：输入构建、模型执行和批量流程。
- `src/eval/`：评分及聚合。
- `src/artifacts.py`、`src/checkpoint.py`：历史路径兼容、请求保存和只读核验。
- `src/prompts/`：多实验共用的版本化模板；实验 05 专用规则恢复提示词实际保存在其 prompts/ 下。
- `graphs/`：无损图编码和 Solidity AST 事实提取，保留原实现字节。
- `tests/`：共用模块测试与固定样例。Astra 专用测试位于实验 02 的 tests/。

根目录 `src`、`tests` 以及包内部分文件为兼容链接，继续支持历史 `src.*` 导入、核验路径和固定哈希。实验 01 专用统计与报告程序的正式位置是 `experiments/01-baseline/code/analysis/`。

在仓库根目录执行 `uv run --offline pytest -q`。专用实现应留在其所属实验；确实由多个实验复用的实现再放入此处。
