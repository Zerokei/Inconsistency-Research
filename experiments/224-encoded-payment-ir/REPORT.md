# 实验 224 · 从已执行的 ABI 编码调用恢复代扣效果

**#8 Connext 与 #55 Bancor 均从 0 个静态候选恢复到 1 个，并取得新的④专用 Taint 有效 confirmed 回执。** 两个回复均指向登记的付款主体和业务指令授权缺口。registry_version 247 的源码哈希与 223 相同。每个非空入口发出一次请求，模型、输出预算、系统提示和问题沿用 223 专用组。此次没有重跑其余五个目标。[逐项评分](results.json) · [独立复核](adjudications.json) · [冻结清单](manifest.json)

| 入口 | 资产 | 付款人 | 收款人 | 金额 | 旧候选 → 新候选 | 终审 |
|---|---|---|---|---|---:|---|
| #8 TransactionManager.addLiquidity | assetId | router | address(this) | amount | 0 → 1 | confirmed |
| #55 TokenHandler.safeTransferFrom | _token | _from | _to | _value | 0 → 1 | confirmed |
| BancorNetwork.convertByPath 自付对照 | _path[0] | msg.sender | 随分支变化 | _amount | 0 → 0 | 静态确认三笔意图均由调用者自付 |

#8 的非原生代币入金分支 L1531 将付款参数交给库函数，L1103 构造固定签名，L1073 执行对应字节串。L1535 将流动性记回 router；回执明确区分这项入账与 router 对本次入金的授权。[源码](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1531) · [终审回执](receipts/5885b90b9026c133b40a.json)

#55 在 L499 定义固定选择器，L538 编码付款指令，L553 的汇编 call 把同一个 bytes 对象的内容及原长度传给目标代币。回执核实底层代扣额度并未约束谁可以从该公开入口选择收款人、付款人和金额。合法自付入口经过同一汇编 helper，三条路径上的付款人都追溯到 msg.sender。[源码](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L537) · [终审回执](receipts/4a283cc7da0caae99ac7.json)

## 实现与边界

新版提取入口调用原 218 引擎，然后用同一次编译的 AST 声明和函数调用帧补充既有 asset_transfer_intent。先沿参数绑定找回固定 ABI 编码，再核对该 bytes 的实际执行位置与执行地址。Solidity 路径检查 call 实参；汇编路径按源码字节位置绑定 Yul 对外部变量的引用，验证目标、数据指针和长度。每个效果保留编码、选择器、执行点及同质化代币接口依据。底层合约真实行为与执行结果仍有赖于具体状态；IR 记录的是调用意图。[版本化 IR 规则](encoded-pull.cjs) · [完整静态投影](static.json)

ERC-20 和 ERC-721 共享 transferFrom 的选择器。该规则要求类型化的 allowance/balanceOf 接口，或编码端同一库向同一 helper 提交同质化 transfer 的佐证。当前支持新建编码直接传入本地 helper 的形式；对任意 bytes、被改写的缓冲区、部分内存切片及更复杂的汇编程序保留未知。没有进行全库误报或留出集评测。按根因合并实验 223 的五项和本次两项，七项历史目标均有端到端命中记录；同一新版的七案例统一指标未测。

## 本地只读核验

以下三条命令分别重新编译登记源码并对照旧版和新版产物、验证八个编译级正反例、核对两份请求体哈希及有效源码引文。测试覆盖同选择器的 NFT 接口、错误选择器、错误偏移、部分长度、不同缓冲区、先前写入、只编码未执行，以及重复应用规则。

```sh
uv run --offline --no-sync python experiments/224-encoded-payment-ir/replay.py
node experiments/224-encoded-payment-ir/test-encoded.cjs
uv run --offline --no-sync python experiments/224-encoded-payment-ir/score.py
```
