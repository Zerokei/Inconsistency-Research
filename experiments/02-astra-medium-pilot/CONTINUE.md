# 实验 02 接续

状态：已完成。冻结 12 个审计，11 份有效 Medium 检测报告，1 次保留的平台拒绝，12 份 judge 响应。配置与结论见 [manifest](manifest.json) 和 [README](README.md)。

从仓库根目录运行 `uv run --locked python -m src.checkpoint` 验证输入清单、缓存身份和全部已保存评分，不需要模型登录。当前没有待补跑的正常请求；保留的拒绝不会自动重试。

需要检查正常 resume 时，可以读取保存请求：

```sh
uv run --locked python experiments/02-astra-medium-pilot/tools/run_codex.py \
  --request-json experiments/02-astra-medium-pilot/requests/detection/*.json \
  --concurrency 2
```

有效结果通过哈希后输出 `SKIP`，拒绝输出 `SKIP BLOCKED`。由于这次拒绝的状态仍为 failed，批处理最终返回非零；它不表示迁移损坏。离线完整性验收使用 `src.checkpoint`。

检测使用 `gpt-6-astra` / Medium，judge 也使用 Medium，外部工具和 delegation 禁用。新推理需要订阅登录 CLI；历史版本为 0.160.0。旧请求中的绝对路径在读取时自动映射到当前仓库，原始文件不变。

本地补充的 `Minter.reconstructed.sol` 不属于冻结输入。新增源码应另建实验，保留本次原始结果。下一步主要比较后续实验的相同报告与 judge drift。
