# Vader 分支题面勘误

原始 `if` 检查 `bytes(signature).length == 0`，因此 `else` 路径上成立的是 `bytes(signature).length != 0`。实验 72 的题面把原始条件直接拼在 `else` 后，容易被读成该路径要求签名为空。

修订题面直接问“当 `bytes(signature).length != 0` 时，普通 CALL 的 `callData` 前四字节来自哪里？”保留 registry 203 的同一源码、候选、模型、可选证据行及正反两种选项顺序。两个请求的属性与证据提问都使用修订后的同一句条件。[请求与修订前后哈希](shadow-input.json)

原题两次均选 `data` 并引 10945 行。修订题两次均选 `bytes4(keccak256(bytes(signature)))` 并引 10948 行，共用 1,970 tokens。这一对照只支持该题对条件表述敏感。原评分和响应仍可单独复核。[本次反馈](shadow-feedback.json) · [原始实验](../REPORT.md)
