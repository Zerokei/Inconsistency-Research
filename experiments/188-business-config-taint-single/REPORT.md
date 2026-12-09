# #113 独立 Taint 终审

Taint 返回 confirmed。按 registry_version 237 的外层入口和根因核对，⑥-B 命中 #113（nftx-m15/AC-INIT-NFTX-01）。模型指出首次调用者经初始化成为 owner，因而可以通过 setFeeDistributor 的权限检查；createVault 后续以保存的地址为目标调用 initializeVaultReceivers。实际部署是否曾开放初始化窗口仍未知。[模型结果](result.json) · [原始回执](receipts/b7973650152eb82a909d4b46a0753235aee89b5abd64d50eba1608742b7dfabf-taint.json) · [登记 finding](../../datasets/test_cases/nftx-m15/description/case.json)

单次运行复用 182 提示词、gpt-6-luna high 与原回复校验。输入为 185 的同入口任务加 187 的 source_proofs，包含源码、写入和使用位置。GT、历史决定与 Decider 意见未进入请求，Decider 调用 0。#113 是已知开发样本。本轮直接进入 Taint，验证了指定入口送达后的下游检出；自动路由的全库表现以及同模型去掉 SMT 证明时的结果仍未测量。[冻结请求身份](manifest.json) · [源码证明](../187-caller-independent-write/result.json)

仓库根目录执行 `uv run --offline python experiments/188-business-config-taint-single/review.py verify` 可离线重建请求、核对哈希、重读模型回执并核查所引行号。运行材料保存在本实验目录。
