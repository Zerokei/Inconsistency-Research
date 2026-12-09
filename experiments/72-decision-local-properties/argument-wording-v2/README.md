# Yield 第二实参的编号示例

实验 72 的这一项检查单函数内某个实参的直接值来源。复测使用 registry 203 的同一段 `PoolRouter.batch` 源码、原候选、原评分和 `gpt-6-luna`，只在事实题和证据题的题干前各加了同一段约定。[原始题目与评分依据](../shadow-review.json) · [修订请求及其原始哈希](shadow-input.json)

> 只对指定调用最外层的实参编号，从左到右、从 1 开始。例如 demo(x, y, z) 中，第 1 个实参是 x，第 2 个是 y，第 3 个是 z。

源码 L13 的 `PoolAddresses(base, fyToken, findPool(base, fyToken))` 将 `fyToken` 用作第二实参。L12 从 `abi.decode(data[i], …)` 的第二项取得该值。按原评分，L12 是来源行，L13 是使用行。[登记源码](../../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L5979)

| 选项顺序 | 原题的选择与引用 | 加入示例后的选择与引用 | 新版按原标准评分 |
|---|---|---|---|
| 正序 | `findPool(...)`，L12 | `findPool(...)`，L12 | 来源错，引用行与标准来源行相同 |
| 反序 | `findPool(...)`，L13 | `abi.decode` 第二项 `fyToken`，L13 | 来源对，引用了使用行 |

同一道题的两次请求共用 1,410 tokens。来源答对由 0/2 变为 1/2，来源和证据同时答对仍为 0/2。两次反馈均为 `degraded`。这组结果留下了两种可能的误差，选错实参，以及选对实参却把使用行当作来源行。它不足以确定原先误答的原因。[原始反馈](../shadow-feedback.json) · [本次反馈](shadow-feedback.json)

按 Detector 的调用方式，属性接口可以写作 `resolve_argument_source(source_slice, call_site, position_from_one, candidate_sources)`。函数名固定所问属性，编号规则和示例固定在模板中。每次调用只填源码、目标位置和候选。返回值包含选中的来源或“证据不足”、引用位置和校验状态。本轮沿用实验 72 的旁路反馈，两种顺序都通过校验才会留下成对确认记录。[题面模板](wording.py) · [返回值校验](../feedback.py)

仓库根目录运行 `uv run --offline python experiments/72-decision-local-properties/argument-wording-v2/wording.py` 可与已存请求逐项核对，检查两种选项顺序下只有题面变化。模型原始响应保存在[复测响应目录](shadow-responses/)。
