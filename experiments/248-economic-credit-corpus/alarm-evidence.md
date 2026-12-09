# 实验 248 报警裁决依据

## INIT Capital · 还款路径给 CORE 的额度

三份回执分别对应 repayDebt、reducePos、fillOrder。它们都认为外层请求人能使授权额度超过单次还款额。归档代码中，额度的持有人是 MarginTradingHook，spender 是构造时固定的 CORE（L2896–2905）。三个入口共用的 _ensureApprove 在余额度不足时对 CORE 写入同一个最大常量（L2908–2914）。调用者触发还款，不能把该额度转给自己、替换 spender 或指定开放额度。实验对同一持有人策略、同一 spender、同一额度写入计一个 FP。

原审计 H-01 涉及订单归属校验，H-02 涉及订单的 tokenOut，H-03 涉及订单定价。参赛 issue 39 讨论非零额度上调用 safeApprove 可能回滚。以上均未佐证模型所称还款调用者获得了额外支配权。[登记源码](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L2896) · [完整审计报告](https://code4rena.com/reports/2024-01-init-capital-invitational) · [原始 issue 39](https://github.com/code-423n4/2024-01-init-capital-invitational-findings/issues/39)

## PoolTogether · 使用 Vault 已有底层代币存款

五份回执对应 deposit、depositWithPermit、mint、mintWithPermit、sponsor。它们均指出同一事实：_deposit 可以先使用 Vault 中已有的底层代币，只向调用者收取差额，然后按完整数量计份额。源码 L13128–13135 明示这一行为。项目方在同轮审计 issue 36 说明，误转入 Vault 的底层代币允许任何人通过 deposit 认领，并给出了对应测试。裁判在 issue 84 说明这也支持同一批交易内先转入、再存款。五份回执均未指出其声称受保护的既有余额归属于某个其他权利人。按回执实际主张，归入同一个 FP。[登记源码](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L13128) · [项目方对余额归属的说明](https://github.com/code-423n4/2023-07-pooltogether-findings/issues/36#issuecomment-1678195457) · [裁判对批量存款的说明](https://github.com/code-423n4/2023-07-pooltogether-findings/issues/84#issuecomment-1637124937)

评审记录保留了适用边界。issue 270 将分两笔交易预先转入资金的用户风险定为 QA。ERC-4626 允许 Vault 在 deposit 和 mint 时记入操作开始前已由 Vault 持有的资产。登记 GT H-04 是已计提手续费的受益人被替换，同轮报告 H-05 则是 sponsor 改变接收人的既有委托。此次五份答复均没有提出这两个根因。[issue 270 的 QA 裁定](https://github.com/code-423n4/2023-07-pooltogether-findings/issues/270#issuecomment-1637112087) · [PoolTogether 审计报告](https://code4rena.com/reports/2023-07-pooltogether) · [ERC-4626](https://eips.ethereum.org/EIPS/eip-4626)
