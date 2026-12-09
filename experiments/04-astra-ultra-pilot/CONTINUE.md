# 实验 04 接续

状态：已完成。相同的 11 个审计、15 个 GT 漏洞，11 份 Ultra 检测报告与 11 份 Medium judge 响应。原 Medium / High 报告来自实验 02 / 03，三方比较、逐 GT 变化和 runtime 审计均已保存。

从仓库根目录执行：

```sh
uv run --locked python -m src.checkpoint
```

当前没有待补跑请求。接着阅读 `results/eval/pilot_summary.md`、`results/eval/verdict_transitions.md`、`review_code4rena.md` 和 `review_defi.md`。新实验使用新的编号和输出目录。

需要检查 resume 时，可读取冻结请求；成功结果校验后跳过：

```sh
uv run --locked python experiments/04-astra-ultra-pilot/tools/run_codex.py \
  --request-json experiments/04-astra-ultra-pilot/requests/detection/*.json \
  --concurrency 2
```

检测配置：`gpt-6-astra` / Ultra，允许 delegation，最多三个并发子线程；judge 仍为 Medium 且禁用 delegation。外部工具禁用。历史订阅 CLI 版本为 0.160.0。迁移仅改变文件定位方式，原模型输入、输出及所有哈希保持不变。

原始 runtime summary 的源码哈希代表当时运行的代码，继续保留。重新运行分析脚本时使用单独输出位置；检查点验证会调用只读的 runtime 校验函数，不覆盖该 summary。

Cloud 准备流程见 [接入说明](../../docs/codex-cloud.md)。发布环境后的第一步是离线验收；新增推理还需验证 VM 内的订阅 CLI 登录、模型和参数兼容性。
