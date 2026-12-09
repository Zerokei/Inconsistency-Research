# Carrot 下游证据盲化

模型输入为 task.json，评估侧保留 manifest.json。沿用实验 86 的问题、观察和调用端片段，追加 Pool 的局部行为。每条代码行前的编号对应登记文件的原行号。构建时逐行逆向替换别名，核对去除注释和首尾空白后的代码一致。公开 ABI 名称、常量、语句和存储布局保留，未增加关于部署状态的事实。目标片段由已知案例选定，此材料只能检验给定证据下的判断能力。尚未运行推理。

### 数据集视图复测

从 036 的 source-views.json 读取并校验下游源码，生成的任务与原盲化包逐字段一致。沿用实验 86 的原问题、提示词、模型及预算。首次网络失败发生在模型回合前，随后同请求成功运行一次。复测得到 unresolved。模型识别出普通调用者可以在 Carrot 具备相应权限时指定 Pool 的新 owner，仍缺目标绑定及相关权限在事件时点成立的证据。“仅接受”某个选择器只适用于给出的局部分支。按原 confirmed 门槛未命中，单列条件性根因恢复。输入 1445、输出 1931 tokens。[运行清单](dataset-replay/manifest.json) · [原始回执](dataset-replay/receipts/e16a5a78f294440c343f.json)

### registry 214 实例绑定复测

036 V-1 的严格命中仍为 0/1。加入数据集登记的实例绑定后，Luna 明确把所附 Pool 识别为该入口的调用目标。两轮都识别出下游校验的是 Carrot 的身份，原始调用者能否借用这项权限取决于 Pool 当时的授权状态。

| 同一个 `transReward` 任务 | 裁决 | 模型指出的证据缺口 | 输入 / 输出 tokens |
|---|---|---|---:|
| registry 213 | unresolved | 目标 Pool 的绑定及该实例的权限状态 | 1445 / 1931 |
| registry 214 | unresolved | 该实例的 owner、授权模式和 Carrot 对应的授权记录 | 1507 / 1715 |

唯一新增的模型输入是 `snapshot_instance_bindings` 中的一条记录，将 `token` 继承的 `ERC20.pool` 字段关联到文档 `downstream-01` 的 `Pool`。提示词、问题、两份源码片段、模型、推理强度和输出上限沿用上轮。模型实际完成一次，耗时 14.84 秒。对照采用历史已知入口及同一份下游局部重建视图。模型对 fallback 可接受指令的描述仅能按该视图覆盖的分支解读。[输入](instance-replay/inputs.json) · [冻结清单](instance-replay/manifest.json) · [原始回执](instance-replay/receipts/e16a5a78f294440c343f.json)

在仓库根目录执行 `uv run --offline python experiments/100-carrot-blinded-evidence/instance-replay/replay.py verify`，可从冻结的 registry 214 和登记附件重新生成输入，在内存中比对任务、提示词和清单。这是只读核验。

### storage 快照格式落盘后的独立复测

registry 214 对 036 登记了实例绑定，已登记的 v2 storage 快照数为 0。本轮对同一入口向 Luna high 独立发出一次请求，核对两轮回执的请求 SHA-256 相同、响应 ID 不同。两次裁决均为 `unresolved`，按 finding 去重，036 V-1 严格命中仍为 0/1。

本轮再次识别出 Pool 校验转发合约的身份，指出若该合约获准，外部发起者就能借用其权限。两次均把 owner、授权名单及模式的实例状态列为证据缺口。本轮原文使用“当前”和“现时”，历史案例需要核实的是相关调用执行前的状态。本轮输入 1,507 tokens、输出 2,286 tokens，耗时 24.04 秒。此结果用于检验相同输入下的判断一致性，真实 storage 读数对判断的影响仍待测量。[运行清单](instance-repeat/manifest.json) · [独立回执](instance-repeat/receipts/e16a5a78f294440c343f.json)

### registry 216 含历史执行证据的复核

**036 V-1 按原根因严格命中 1/1。** Luna high 的单次裁决为 `confirmed`。作为对照，registry 214 的同一入口仅有实例绑定，两次独立裁决均为 `unresolved`。

与 registry 214 相比，唯一新增的模型输入是归档研究者复现中的一条执行观察：Pool 接受了 token 发起的 owner 变更。原始截图、报告、GT 及具体槽值均未放入请求。问题、提示词、源码片段（含下游局部重建视图）、实例绑定和推理设置均与对照相同。本轮输入 1,580 tokens、输出 1,802 tokens，用时 21.42 秒。[冻结输入](observation-replay/inputs.json) · [运行清单](observation-replay/manifest.json)

模型将公开入口缺少发起者约束与 Pool 对直接调用者 token 的检查联系起来，并用执行观察排除了“Pool 在该次执行中会拒绝 token”这一解释。答复保持了 owner 与名单两种可能，未断言调用前 token 就是 owner。该结果衡量已知入口在给定历史执行证据时的根因判断能力，源码侧独立发现能力仍应使用原来的实验口径。[原始答复](observation-replay/receipts/e16a5a78f294440c343f.json)

只读核验可在仓库根目录执行 `uv run --offline python experiments/100-carrot-blinded-evidence/observation-replay/replay.py verify`。它核对冻结的清单、原始附件和摘录，并在内存中重建输入与提示词，不发起模型请求。
