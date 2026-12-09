# GymVaultsBank 结构体构造赋值回归

实验 194 的单项目 E2E 将 #15 从漏报恢复为命中。Taint 确认 `GymVaultsBank.initialize` 的首次配置根因，1 TP、0 Other_TP、0 FP、0 FN、0 待裁决。实际业务实例是否曾开放未初始化窗口仍未知。[逐根因评分](scores.json) · [终审结果](taint/evaluated.json)

本次使用 registry_version 237 登记的 GymVaultsBank，验证⑥-B 对结构体成员作为业务合约调用目标的检测。沿用 192 的多文件原始编译输入和 193 的入口分流，只选 GymVaultsBank 为生产目标。该案为已知开发样本。[冻结范围、模型与哈希](manifest.json)

## 写入与使用

公开入口 `initialize` 的第二个参数 `_gym` 在第 114 行传给具名成员 `rewardToken`。第 381 行和第 700 行的 `IERC20(rewardPoolInfo.rewardToken).approve(...)` 都向这个已保存的代币合约发起 ABI 调用。以前的整体写入规则要求结构体右值本身来自输入，因而在构造表达式处丢失来源。194 把每个可追踪的地址实参与 solc 结构体成员声明绑定，按声明顺序或具名参数取值，再对齐后续读取的字段路径和映射键。新分支要求读端是接口调用目标或已识别的结算资产。[写入实现](detector.cjs#L156) · [用途匹配](detector.cjs#L143) · [真实源码与读写行号](inventory.json)

本次新增支持构造点与结构体声明在同一源码单元、直接写入持久字段的一层地址成员。位置参数、乱序具名参数、同一构造中的两个独立地址、常量、不同映射键和仅作付款收款人的地址均有编译回归。190 的五份历史开发样本与旧版对比，A、B 两组全部静态输出逐项一致。[回归测试](test.cjs)

## 入口分流

193 的四个 setter 仍获得相同处理。本次新增两个入口，`initialize` 写入同一字段且没有预设 owner 限制，`setRewardPoolInfo` 写入同一字段但受 `onlyOwner` 约束。共 6 个候选，4 个通过 owner 证明排除。SMT 对 `initialize` 的结构体成员写入返回 `unknown`，随后 Decider 返回 `concern`。另一个送预筛的 `setFarmingAddress` 与 193 的请求字节完全一致，复用其有效的 `compliant` 回执。仅 `initialize` 进入 Taint。[owner 证明](owner-proofs.json) · [SMT](proofs.json) · [预筛路由](routes.json)

终审指出 `initializer` 限制初始化次数，配置生效前没有校验首次调用者身份。对照源码，第 381、700 行的代币授权各自独立支持合约目标判定。终审说明还将单池存款概括进了奖励代币的调用效果，第 703 行直接调用的合约实际是 `singlePoolAddress`。计分采用经核实的代币授权证据。[终审回执](taint/receipts/d7d35610e3b2b30f3f05042d7d7f9d7a6f04393138fc411501df8913be18b256-taint.json) · [三个调用的源码](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L700)

相对实验 193，本项目的登记命中从 0/1 变为 1/1。全库召回和独立项目误报未复测。此前最近一次全库测量仍见[实验 191](../191-business-config-transfer-corpus/REPORT.md)。本次按用户选择，只在本地保存 Scanner 进度。

## 只读复核

在仓库根目录执行以下命令。可复核新旧前端、冻结请求、两级模型回执和人工核对过的计分。

```sh
node --test experiments/194-struct-constructor-writes/test.cjs
uv run --offline python experiments/194-struct-constructor-writes/run.py verify-front
uv run --offline python experiments/194-struct-constructor-writes/run.py check-decisions
uv run --offline python experiments/194-struct-constructor-writes/run.py verify
uv run --offline python experiments/194-struct-constructor-writes/score.py
```
