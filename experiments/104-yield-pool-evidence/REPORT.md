# Yield 173 的模拟地址绑定与下游实现复测

对实验 86 已归档的 `PoolRouter.batch` 入口做单例诊断。只补模拟地址时，Taint 仍判待核。补入下游源码后，第一次触及输出上限，第二次完整作答，明确指出 LP 持有人授予 Router 的额度没有约束本次外层指令的发起者，按根因命中 `AC-ROUTER-ALLOWANCE-01`。[登记定义](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json) · [补测原始答复](binding-and-source-16k/receipts/d786e044647a8ae926a3.json)

| 输入和预算 | 源码有效行 | 输入 / 输出 token | 用时 | 裁决及根因匹配 |
|---|---:|---:|---:|---|
| [实验 86 原回执](../86-full-detector-e2e/receipts/d786e044647a8ae926a3.json)，上限 4,000 | 121 | 2,364 / 2,353 | 23.41 s | 待核，缺少下游受保护效果 |
| [A，仅加模拟绑定](binding/receipts/d786e044647a8ae926a3.json)，上限 4,000 | 121 | 2,623 / 1,778 | 18.25 s | 待核，已识别 Pool 身份，仍要求 Pool 实现 |
| [B，绑定和源码](binding-and-source/receipts/d786e044647a8ae926a3.json)，上限 4,000 | 765 | 9,964 / 4,000 | 36.15 s | 截断。4,000 个 token 全部用于推理，无最终裁决 |
| [B，独立提高上限](binding-and-source-16k/receipts/d786e044647a8ae926a3.json)，上限 16,000 | 765 | 9,964 / 2,768 | 25.93 s | 确认，严格命中 1/1 |

## 如何判定命中

最终答复指出 Pool 的 LP 代币使用下游调用者 Router 的身份检查额度，而入口允许另一主体决定本次指令。它同时指出目标须为工厂登记的 Pool、持有人须有足够余额及对该 Router 的额度，并把实际余额与实际授权标为未知。答复引用了入口、调用帧、继承声明、额度和余额检查，均能在本次请求中找到。A 回答了谁在调用，停在允许什么受保护效果这一问。[输入 B](binding-and-source/inputs.json) · [模拟场景](../../datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-address-r1.json)

## 证据与解释范围

registry 216。A 在原任务只增加一个中性模拟绑定。B 复用 A 的问题、入口、绑定和原有源码行，增加 644 行，其中包括 Router 构造绑定，以及 PoolFactory、Pool 和三个基类的实现。人工选择的是整段合约，注释与空行沿用实验 86 的处理方式。两组均用原提示词、同一输出结构和 `gpt-6-luna / high`，模型没有工具。登记 GT 与裁决规则仅供评估使用。[冻结清单](manifest.json)

在相同的 4,000 输出上限下，两组都没有产出严格命中。16,000 上限的独立补测使用与 B 逐字相同的输入。实际用量低于 4,000，一次截断只说明该次推理耗尽预算。该实验说明 Taint 在给定模拟绑定和实现时能判断这一历史案例。它没有单测只给下游源码，无法确定模拟地址是否必要；人工选段的结果也不能计为自动 Task Builder 的全量 E2E 改善。

## 离线核验

在仓库根目录分别运行 `uv run --offline python experiments/104-yield-pool-evidence/replay.py verify` 和 `uv run --offline python experiments/104-yield-pool-evidence/budget_replay.py verify` 可重算两组任务、提示词、源码范围及补测输入。在本目录运行 `shasum -a 256 -c SHA256SUMS` 可核验三份原始回执与实验文件。核验不调用模型。
