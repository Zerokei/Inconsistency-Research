# 实验 250 · E2 内联编码代扣

在 registry_version 247 的 Anyswap 登记入口上，使用相同源码、编译器和分析边界，原 E2 生成 0 个候选，扩展后生成 1 个。该案为预先指定的开发样本。[清单](manifest.json) · [原始与扩展输出](static.json)

| 静态证据 | 本案结果 |
|---|---|
| 可达调用 | 入口第 483 行，在第 497 行调用内部库，第 141 行将内联编码交给底层调用 |
| selector 与参数类型 | 固定的 transferFrom selector，参数依次为 address、address、uint256 |
| ERC-20 识别依据 | 同库第 135 行对相同位置的资产形参使用 transfer(address,uint256) 的 selector 及字段布局 |
| 角色 | 调用者为 msg.sender，付款人为 from，执行者为路由合约，资产为 path[0].underlying()，数量为 amountIn，代币直接收款方为 path[0] |
| 业务参数 | 第 496 行展示 permit 的入参，第 508 行展示业务事件的参数，其中包括业务收款人 to |
| 静态范围 | 识别源码发起的代扣意图。外部代币的实际实现和目标链结算超出本次源码证据范围 |

原 Task Builder 从实验 223 选取源码上下文，225 绑定代扣义务，231 补充编译器声明。终审使用实验 233 的原提示、实验 238 的预算和相同输出格式。静态层新增的规则证据另存于本实验。任务中保留原有角色与源码格式。[冻结请求](request.json) · [输入指纹](pins.json)

原 E2 提示在唯一一次请求中返回 `confirmed`，回执完整，引用的第 494、496、497、498 行均在任务包内。模型指出，付款人 `from` 签署的许可赋予路由代扣指定资产和数量的权限，但没有绑定提交者选择的路径和本笔业务参数。路由随后据此发起扣款并存入。按 registry_version 247 的源链授权根因裁决，命中 `AC-PERMIT-ORDER-01`，计 1 个 E2 TP。[原始回执](receipts/a6d6530c1f60906575c27ac625d088dec744f72eb85efcdce5febcaf4b983f0d-taint.json) · [逐根因裁决](adjudication.json)

回执具体点名的是 `path[0]`。事件中的业务收款人 `to` 和目标链参数已随源码提供，模型没有逐项列举。目标链结算与实际损失仍待证。本次新增覆盖限于这个指定开发样本。

## 核验

从仓库根目录运行以下只读检查。第一条重新编译已登记源码，构建原版与扩展版候选，并逐字节核对冻结请求。第二条以 10 个编译器构造样例核验角色绑定、选择器、代币类型歧义、无分发的编码和原有编码形态。

```sh
uv run --offline python experiments/250-inline-encoded-order/run.py check
node experiments/250-inline-encoded-order/test-inline.cjs
uv run --offline python experiments/250-inline-encoded-order/run.py inspect
```

本次只评一个已知入口。全库新增候选、Precision 和留出项目 Recall 均待测。
