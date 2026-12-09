# GYM fixed 地址与旧受害代理：现有证据的身份边界

本记录只依据仓库已有材料和新取得的 BscScan upgrades 页面文本作身份关系检查；不重复调用 RPC。

## 目前可以确定的事实

- 攻击交易 `0x8432c1…096e6`（区块 18501050）的 receipt 在旧受害地址 `0xa8987285…59f2` 上发出 `Deposit`，事件的 owner/调用方关联攻击合约。这确认 `0xa898…` 是攻击路径实际触及的旧 pool 代理/入口。
- Sourcify 将 `0x7df0bc…328b` 的创建码和运行码与 `GymSinglePool.sol` 标记为 `exact_match`，部署交易为 `0x07c916…bbb5`，区块 18502252，部署者与旧 pool 创建者相同。它不是自身的代理（Sourcify `proxyResolution.isProxy=false`）。
- fixed 实现的 `initialize()` 为外部 initializer，不会写入 `vaultContractAddress`；`depositFromOtherContract` 由 `onlyBank` 检查其 storage 中的 `vaultContractAddress`。因此对 `0x7df…` 本地址做 `eth_call` 或读取其 storage，只描述该地址自己的状态。

新取得的 BscScan 地址页 upgrades 表明确列出：旧受害代理 `0xa898…` 是 TransparentUpgradeableProxy；它在区块 **18502357**、交易 `0xbd55c02bfc9a9940df2a4a82ea0e7edb0ee765f31bdfedc4df2c91581e95c01c` 升级到 `0x7df…`。`0x7df…` 在区块 18502252 部署，先部署后接入旧 proxy。表中之后区块 18503449 又有下一次升级。身份疑问因此已解决：**0x7df 是旧受害 pool proxy 短暂使用的 fixed implementation，不是新业务 pool 实例；受害 proxy 地址仍是 0xa898…。**

## Bank caller 源码可以补入 fixed 上下文

- `GymVaultsBank-historical-excerpt.sol` 源自 Bank implementation `0x74fa…591a` 的 exact-match 编译源码。`source-provenance.json` 列出该 Sourcify match 的 14 个 source units；其实现部署区块为 18389812。`bank-upgrade-receipts.json` 记录 Bank proxy `0x829174…95de` 在 18389843 升级到该 implementation，并在 19169255 才升级离开它。因此 `0x74fa…` 正是 pool fixed 升级区块 18502357 的同期 Bank implementation，可以将完整 14 个编译输入作为 fixed 调用上下文登记。
- 该实现 `claimAndDepositSinglePool`（源行 686–711）从 `userInfo[_pid][msg.sender]` 计算调用者奖励；先将奖励扣除关系分成后，把剩余同额代币 `safeTransfer` 到 `singlePoolAddress`，随后调用其 `depositFromOtherContract`，用户受益地址为 `msg.sender`。这为 normal Bank caller 路径提供了真实代码上下文，足以检查它不会凭空制造已记账的奖励余额。
- 同期实现身份、later getter 与 normal tx 的证据要分开表述：Bank proxy 在 fixed 升级时的 implementation 由 upgrade receipt 支持；pool proxy 当前 `vaultContractAddress` getter 指向 Bank proxy、以及区块 20282866 的 normal transfer + Deposit receipt，支持同一 Bank proxy 是后续调用者。但该 normal tx 发生于 Bank proxy 已在区块 19169255 更换实现之后，**不能**作为 0x74fa 实现发出该笔调用的证据。
- 仍未取得 pool proxy 在区块 18502357 精确时点的 `vaultContractAddress` 历史读值。当前 getter/后续 normal tx 不能严格证明该 slot 当时的历史值；不过这是对某个区块的具体实例 storage 复原，不是剩余 fixed 源码权限缺口。源码复核可在明确这一界限后结束：固定 pool 入口代码和同期 Bank caller 代码均已具备，`onlyBank` 关系是 pool proxy 的 `vaultContractAddress` 与 Bank proxy 的地址匹配。

## 代理身份与本体 storage 的区别

`0x7df…` 不是自身代理，不等于它没有被用作**另一个**代理的 implementation。EIP-1967 代理在自己的 implementation slot 指向逻辑合约；逻辑合约的 Sourcify 身份仍会是 `isProxy=false`。当前 BscScan upgrades 表正是提供了它被旧 `0xa898…` proxy 使用的证据。

同理，`0x7df…` 本地址 `initialize()` 可由任意账户成功模拟，只能说明该地址本身未初始化且初始化入口可调用；如果它是逻辑实现，代理在 delegatecall 下使用的是 `0xa898…` 自己的 initializer/owner/vault storage。这个模拟结果不能证明 `0xa898…` 的代理 storage 未初始化或仍可被抢先接管。

## 对已有 trace-analysis.json 结论的提醒

新取得的升级表证明 `0x7df…` 是 `0xa898…` 在 fixed 窗口使用的 implementation，因此上述 `fixed_pool_bank.status = zero; pool is uninitialized` 和“claimable now”只能解释 `0x7df…` implementation 自身 storage，不能用于判定旧代理是否可接管；原 trace-analysis 的该段结论已被新证据推翻。`0xa898…` 的当前 getter 与后续 normal receipt 支持 Bank proxy `0x829…` 为 configured caller，但后者发生在 Bank 实现版本更换之后。不要声称 20282866 的 normal transaction 使用了 0x74fa Bank implementation。

身份链已确认；同期 Bank implementation 源码可作为 caller context 补齐。尚缺的是 exact block 18502357 的 proxy storage getter 值，属历史状态细节，不应继续阻塞正常源码授权审查。对 fixed 源码的范围结论应为：`depositFromOtherContract` 已由 `onlyBank` 限定至 proxy storage 中配置的 Bank，已补全同期 Bank 正常入口代码，没有看到普通调用者可绕过 guard 的新路径；不要进一步写成对所有历史状态/未来升级的绝对安全证明。
