# 实验 03 接续

状态：已完成。相同的 11 个成功 Medium 样本，11 份 High 检测报告和 11 份 Medium judge 响应。配置与结论见 [manifest](manifest.json) 和 [README](README.md)。

从仓库根目录运行 `uv run --locked python -m src.checkpoint`。它会在临时目录重建评分并与保存结果比较。当前没有待补跑请求。

需要检查 resume 时，读取保存的检测请求；哈希一致的成功结果直接跳过：

```sh
uv run --locked python experiments/03-astra-high-pilot/tools/run_codex.py \
  --request-json experiments/03-astra-high-pilot/requests/detection/*.json \
  --concurrency 2
```

评估请求在 `requests/eval/`，响应在 `responses/eval/`。重建分析时通过 `--output` 写入新的目录，保留历史 `results/`。原始 prompt、schema、报告、GT 和缓存身份校验继续生效。

检测使用 High，judge 使用 Medium，外部工具和 delegation 禁用；历史订阅 CLI 版本为 0.160.0。原实验 02 的拒绝样本不进入本配对队列。下一步参考实验 04 的三方比较，区分检测变化与 judge drift。
