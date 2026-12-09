# 实验 129 · TaskBuilder 后的 Decider 全队列实测

2026-11-24，registry_version 235。84 个新请求全部取得有效回执，另 3 个入口复用实验 118 中请求字节相同的答复。按预先约定的规则，Decider 会暂缓 27/87 个入口，其中 **14 个已有排除依据，13 个仍需审查**。11 个开发 GT 全部选择 `concern`。据此保留默认的 `shadow` 模式，使用模型建议安排复核顺序。[逐项决策](decisions.json) · [分组统计](results.json)

| 实验 127 对入口的判断 | 入口数 | 包完整 | 模型建议暂缓 | 按既定规则暂缓 | 继续送 Taint（apply） |
|---|---:|---:|---:|---:|---:|
| 已有排除证据 | 40 | 21 | 33 | **14** | 26 |
| 满足额外条件才可排除 | 27 | 12 | 15 | **9** | 18 |
| 有理由保留的其他入口 | 9 | 5 | 6 | **4** | 5 |
| 开发 GT | 11 | 9 | 0 | **0** | **11** |
| 合计 | **87** | **47** | **54** | **27** | **60** |

模型选择了 49 次 `compliant`、5 次 `out_of_scope` 和 33 次 `concern`。冻结规则只在覆盖完整、未截断的包上应用前两种选择。按该规则，27 项暂缓中有 14 项（51.9%）符合逐项复核的排除结论，其中 9 项依靠协议地址或角色，3 项依靠账户或对象约束，2 项依靠公开操作的业务语义。加上实验 128 静态排除的 25 项，两阶段合计找到人工排除目标中的 **39/65（60.0%）**。[实验 128 基线](../../128-receiver-exclusion-proofs/results.json) · [冻结复核表](../../127-receiver-manual-audit/CASES.md)

13 项分歧说明了仅凭包完整标记自动暂缓的局限。9 项仍依赖外部名册的写权限、初始配置或外部实现。另 4 项原本就有理由保留，其中 2 项虽有 caller 比较，但缺少对授权地址写权限的保证，另 2 项的 modifier 计算条件却没有拒绝调用。这里统计的是入口是否已有充分证据退出本轮审查。13 项的实际漏洞状态需单独裁决。[冻结复核表的第 7–9、11–12、34、47–48、69–70、84–85、96 项](../../127-receiver-manual-audit/CASES.md)

## 运行与复核

沿用实验 129 的模型、提示词、87 包清单、串行预算和分流规则。新请求只含中性源码片段、函数签名、调用点等上下文。收到答复后才在本地关联人工标签和 GT。新增调用的回执共记录 376,368 个输入 token、84 个输出 token，费用为 0。默认 `shadow` 模式将全部 87 份保留在 Taint 队列，`apply` 离线回放保留 60 份。本轮未运行 Taint 推理，端到端 precision 和留出项目上的效果仍待测。[冻结协议](../manifest.json) · [本次运行清单](manifest.json)

以下命令在仓库根目录运行。`packet_dir` 指向实验 128 重建的 `review` 目录。Node 入口 `postBuild` 可通过 `receipts` 参数指定本次回执目录，复核时无需联网。[任务包重建说明](../../128-receiver-exclusion-proofs/README.md) · [构建入口](../build.cjs)

```sh
run_dir=experiments/129-post-builder-decider/online-v1
uv run --offline python experiments/129-post-builder-decider/stage.py "$packet_dir" --frozen --receipts "$run_dir/receipts" | diff - "$run_dir/decisions.json"
uv run --offline python experiments/129-post-builder-decider/evaluate.py "$run_dir/decisions.json" | diff - "$run_dir/results.json"
```
