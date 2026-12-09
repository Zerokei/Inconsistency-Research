# 实验 98 · 补入事件版本的 BabySwap 计奖源码

同一组 9 个入口、18 份完整答复。通用版严格命中 BabySwap V-1 从 0/9 到 9/9，v28 从 0/9 到 7/9。两版均确认了原事件登记入口，也各命中 1/1 个去重机制。[配对裁决和原文理由](paired-review.json) · [请求指纹](manifest.json) · [计分规则](protocol.md)

| 从实验 97 的哪种状态开始 | 通用版转为根因命中 | v28 转为根因命中 |
|---|---:|---:|
| 入口待核 | 4/4 | 4/6 |
| 已报警，但原确认理由不匹配 V-1 | 2/2 | 1/1 |
| 原先排除 | 3/3 | 2/2 |
| 单独看原先明确留下的计奖疑点（与上面重叠） | 5/5 | 5/7 |

## 计奖合约的版本依据

DeFiHackLabs 的事件资料同时列出 Router 和 SwapMining。BSC 事件交易位于区块 21,811,980，保存的历史调用记录中有 12 个从登记 Router 到计奖地址的直接 CALL，选择器对应 `swap(address,address,address,uint256)`。三个归档节点返回的前一区块 Router 配置槽均指向 `0x5c9f1A9CeD41cCC5DcecDa5AFC317b72f1e49636`。该地址当时的运行字节码逐字节匹配 Sourcify 的链上及重编译字节码。合约为直接部署的 SwapMining，编译器为 Solidity 0.7.4，runtime SHA-256 为 `6af01f86134b567241e4ac387a3a48f2888f3eaffdda360afd63f9fe8c83decb`。[事件资料](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2022-10/BabySwap_exp.sol) · [历史交易](https://bscscan.com/tx/0xcca7ea9d48e00e7e32e5d005b57ec3cac28bc3ad0181e4ca208832e62aa52efe) · [版本与调用帧核对](provenance/binding.json)

在实验 97 原始的 documents 后，仅附加 SwapMining 的资格校验、数量换算、池及用户记账、奖励支付相关片段，以及计奖合约所用的 BabyLibrary 交易对地址计算。两臂均为 gpt-6-luna high，每入口每臂一次。补入的证据显示计奖端校验调用者为配置的 Router、两种资产已获准且存在合格池，然后按 Router 提供的 amount 换算 quantity，增加池和用户记录，用户数量参与奖励分配。矿池地址按计奖端自己的 factory 推导；计奖函数未核对 Router 实际选择的成交池或实际成交量。[计奖端源码](provenance/SwapMining.sol) · [地址计算](provenance/BabyLibrary.sol)

## 两个版本的分歧

v28 将 `swapTokensForExactTokens` 和 `swapTokensForExactETH` 从待核改为排除。它正确区分了请求指定的末跳输出和按储备反算的中间跳数量，也看到了池和用户记账，但把独立的矿池准入检查视为足以解释这条路径。它未把获准计奖的池与实际成交依据之间的缺口判作风险。另一条指定输出量入口 `swapETHForExactTokens` 却确认了相同的多跳数量和矿池关联问题。通用版在后一入口同时报告了一项手续费疑点；计入 V-1 的依据仅为它独立说明了未核验的路由数量进入共享奖励池记账。[逐参数最终答复](scores.json)

只有这组同项目正例，每份新请求只有一次采样。本轮支持在这个案例补全跨合约证据，不能据此估计全库误报率或证明某版 prompt 普遍更优。实验 97、数据集和模型设置均沿用各自的版本记录。

在本目录执行 `uv run --offline python mining_replay.py verify` 及 `uv run --offline python rescore.py verify`，可复核追加的源码、请求指纹、18 份原始回执、逐参数判断和配对计数；`shasum -a 256 -c results.sha256` 核对归档文件。
