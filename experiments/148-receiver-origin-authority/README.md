# 实验 148 · 接收入口的来源授权

本版逐项判断接收入口产生的业务效果是否依赖指定组件、获准组件集合或绑定本次操作的等价凭据。可以合法公开执行的操作存在其他实现缺陷时，将该效果排除出来源授权家族。合法独立用途、交易内的配套动作和资金权益的归属分别取证；缺少来源义务的证据时保留待证。[修订后的提示词](prompt.txt) · [接收端裁决与校验](detector.py)

## 运行入口

实验 134 的 TaskBuilder 与默认 apply 的 Decider 交付中性任务包。针对单份任务运行当前 Taint：

```sh
uv run --offline python experiments/148-receiver-origin-authority/detector.py prepare "$PACKET"
uv run --offline python experiments/148-receiver-origin-authority/detector.py run "$PACKET" --run-dir "$RECEIPT_DIR"
uv run --offline python experiments/148-receiver-origin-authority/detector.py verify "$PACKET" --run-dir "$RECEIPT_DIR"
```

单任务默认输出上限为 20,000。校验器要求确认项给出来源类别，并同时引用 B 的接收入口和生产调用点。与来源分类矛盾的答复记为无效。能否匹配特定 GT 由独立评估决定。

## 结果

| 同一组 10 个目标，32 个候选 | 有效答复 | TP | FP | Other_TP | FN | 家族 Precision | 家族 Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| 142 按新家族重评 | 32 | 9 | 7 | 3 | 1 | 56.25% | 90% |
| 148 逐任务相同预算 | 29 | 8 | 7 | 3 | 2 | 53.33% | 80% |
| 148 仅补全 3 项截断 | 32 | 8 | 7 | 4 | 2 | 53.33% | 80% |

补全后 16 个入口至少有一项确认，8 个证据不足，8 个排除。Gondi 的资金分配被排除，清算通知因合法来源范围及下游配置未知而待证，成为新增 FN；Decent M-02 仍未命中。Decent M-03 识别了桥后来源缺口，答复正文要求查适配器集合，结构化来源却选了单一组件。Yield 的两个效果都为待证。已有 7 个 FP 中 5 个再次确认，Spartan 的剩余入金和 Vader 冷却后写入未再确认；新增 Vader 普通 swap、基础币 sync 的 Router 排他义务各 1 项。[同预算结果](results.json) · [补全后的结果](completion/results.json) · [首轮逐效果复核](adjudications.json) · [补全复核](completion/adjudications.json)

独立复核将零入金即可设置 Anchor 的效果匹配到同版 H-10 明确记载的一个环节。其余家族外命中为 NOVO allowance、Vader Synth 兑付币种及另一赎回入口的 M-17。M-17 来自扩展预算后的答复。比较仅针对已知开发队列。[原审 H-10](https://code4rena.com/reports/2021-04-vader#h-10-anyone-can-list-anchors--curate-tokens) · [原审 M-17](https://code4rena.com/reports/2021-04-vader#m-17-vaderredeemtomember-vulnerable-to-front-running)

## 配对实验

采用实验 142 的全部 32 份开发任务，逐项匹配源码、模型 `gpt-6-luna`、推理强度 high 和输出预算（22 份 10,000，10 份 20,000）。处理变量为 Taint 指令、输出中的来源分类及其一致性校验。实验 119 的源码清单和实验 136 的冻结任务保留了当时交付的材料；registry_version 236 仅用于评估。[实验清单与请求摘要](manifest.json) · [原始源码清单](../119-source-authorization-workload/inventory.json)

家族目标从 11 项缩为 10 项。Yield M-07 留在队列中作为家族外已知问题，另对比 Gondi 的单一来源、Decent 的获准集合以及既有 7 个独立 FP。先按同一口径对旧版重评，再比较新旧实测。重复的确认效果按独立根因计一次。[原队列与旧版裁决](../142-receiver-taint-output-budget/results.json) · [registry 236 的根因调整](../142-receiver-taint-output-budget/finding-rescore-r236.json)

从仓库根目录离线复核。首轮 verify 打印 3 项截断并以非零状态退出。补全队列以写入时冻结的首轮回执摘要选样。

```sh
uv run --offline python experiments/148-receiver-origin-authority/experiment.py verify
uv run --offline python experiments/148-receiver-origin-authority/score.py | diff - experiments/148-receiver-origin-authority/results.json
uv run --offline python experiments/148-receiver-origin-authority/completion.py verify
uv run --offline python experiments/148-receiver-origin-authority/score.py --completed-queue | diff - experiments/148-receiver-origin-authority/completion/results.json
uv run --offline pytest -q experiments/148-receiver-origin-authority/test_detector.py
```
