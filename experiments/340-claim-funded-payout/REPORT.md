# 实验 340 · 用已入金的账户权益解释兑付

Scanner 1.0.0.dev7 在实验 339 的 253 条合约向 caller 付款的目的地报警中消掉 **1 条已核实的误报**，位于 Lybra。91 个审计场景、100 份源码配置的总报警从 **2848 降至 2847**。45 个既有同根因 GT 的图见证均保留，未出现新增报警。数据范围为 registry_version 412 修订 2。[冻结清单](manifest.json) · [逐项证据与结果](results.json)

| 同一批输入与计分口径 | 实验 339 | 实验 340 |
|---|---:|---:|
| 合约向 caller 付款的目的地报警 | 253 | 252 |
| E2 全部报告行 | 895 | 894 |
| 五族全部报告行 | 2848 | 2847 |
| 开发集同根因命中 | 45/57 | 45/57 |
| 全部同根因命中 | 45/123 | 45/123 |

## 哪条依据改变了判断

Lybra 的 `StakingRewardsV2.stake` 第 85–87 行从 caller 把 `stakingToken` 转入合约，检查本次转账返回成功，然后给 caller 增记余额。`withdraw` 第 95 行先扣掉 caller 在同一账本里的权益，第 97 行用同一资产向其兑付。这条路径给出了“谁有权选择本次收款人”的依据。抽取器把它连到这一次付款的选择者决定。只从匿名图中移除这条依据再求解，第 97 行恢复报警，两次求解的付款路径均可行。[Lybra 冻结源码](../303-scanner-037-full-rescan/sources/15/151509025235c9bced89b3bf5610ae824cb900044f6eb993b60082fc3f8aa8e7.gz) · [复算代码](evaluate.py)

实现按同一编译宿主检查哪些写入能建立这项权益，追踪入金所用的资产、成功条件和增记账户。兑付时匹配扣减账户、资产和付款使用的输入值或清零前读出的余额。这里的值引用用来把一次扣减连到具体付款，未估算市价、兑换率或滑点。资产转账遵循类型化 ERC-20 接口的名义含义。项目名、入口名、GT 和模型裁决均不参与这项绑定。匿名图的求解规则沿用实验 339。[语义抽取](../../Scanner/scanner/authorization/claim_payout.py) · [图规则](../../Scanner/scanner/authorization/rule.py)

## 小范围迭代

| 面板 | 实际观察 |
|---|---|
| Lybra，1 个付款决定 | 1 个取得完整兑付依据，消掉 1 条已知 FP |
| Stax，8 个付款决定 | 0 个取得新依据，原有 6 个风险判断保留。常规质押和迁移两个入口都能增记同一账本，只验证常规入金不足以说明整本账的来源 |
| 构造的角色、资产和路径对照 | 自己兑付、自选收款人、显式绑定账户、保存旧余额再清零均得到覆盖。换成他人账户、另一资产、独立数值、可跳过的扣减或重复付款时仍报警 |

两个真实宿主的 9 个决定逐项对齐常规 CLI 的路径可行性、风险位和兑付证据。快速回归默认读取逐项预期，一项改变就指出对应入口。复用冻结的编译中间表示，一次重放和比对用时 0.148 秒，不含编译。构造对照通过正常 CLI 从源码运行，冻结记录中的 49 项含继承所得的宿主与方法组合。Scanner 测试共通过 48 项和 48 个子测试。[快速回放](quick.py) · [逐项预期](panel-expected.json) · [独立项目 Stax 的源码](../303-scanner-037-full-rescan/sources/d6/d610cceae156861882459939958020b1b5afdf9c5a2e5e00dd27911fe38f3290.gz) · [构造对照](../../Scanner/tests/test_claim_funded_payout.py) · [对照结果](controls.json)

最终验收复用小面板同一实现的 2 份 CLI 结果，再补跑 98 份。逐项核对了两版的配置、源码指纹、请求、决定和实际报告位置，对 45 项保留的同根因见证重新求解。全程复用 653 份不同的语义回执，新增模型请求为 0。[运行与结果指纹](artifacts.json)

## 哪些地方值得继续验证

253 条基线报警中，有 **233 条**所在合约至少有一个入口包含当前抽取器无法建模的操作。当前实现遇到它就停用整个合约的兑付证明，以免漏掉可以改写同一账本的路径。其中 **213 条**的报警入口自身就有此类操作，另 **20 条**仅受同合约其他入口影响。这些计数描述的是实现停止构造证明的位置。剩余 252 条的真实 FP 数及全量 precision 仍须裁决。

下一轮可从这 20 条取小样本，验证能否证明未识别操作触及哪些存储。只有能排除它影响目标账本和对应资产时，才继续构造兑付依据。这 20 条的其他前提仍需逐项检查。[计数与逐项变更](results.json)

## 复测入口

在仓库根目录运行。日常改抽取逻辑先重放两个宿主，再跑源码对照。编译前端变化时用 `quick.py --rebuild` 重建面板。阶段验收使用独立输出目录；相同版本的小面板结果可以在该目录直接续跑。

```sh
uv run --offline python experiments/340-claim-funded-payout/quick.py
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_claim_funded_payout.py
uv run --offline python experiments/340-claim-funded-payout/run.py /tmp/claim-payout-panel
uv run --offline python experiments/340-claim-funded-payout/quick.py --compare /tmp/claim-payout-panel
```

核对本报告只需运行 `uv run --offline python experiments/340-claim-funded-payout/evaluate.py`，直接复算冻结数据。如需重新编译全部项目，`run.py /tmp/claim-payout-panel --full` 会写入本实验的扫描归档，复现实验时应在单独检出目录执行。
