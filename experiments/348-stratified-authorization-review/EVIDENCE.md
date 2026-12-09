# 同一授权关系在源码和冻结图中的对照

代码行来自各配置的已校验源码。图依据和风险位直接读取 Scanner 1.0.0.dev11 输出。

## Spartan

报警 `formal-c4-spartan--1/36/0`，决定 `debit`。

源码 `contracts/Pool.sol`，SHA-256 `8439d190203668238744e8975a07b503f59de664a114ede30f9c2ae21b7818aa`。

```solidity
 105  function transferFrom(address sender, address recipient, uint256 amount) external virtual override returns (bool) {
 106  _transfer(sender, recipient, amount);
 108  if (_allowances[sender][msg.sender] < type(uint256).max) {
 109  uint256 currentAllowance = _allowances[sender][msg.sender];
 110  require(currentAllowance >= amount, "!approval");
 111  _approve(sender, msg.sender, currentAllowance - amount);
 134  _balances[sender] -= amount;
 135  _balances[recipient] += amount;
```

冻结图的依据为 `paired allowance consumption`、`own balance`、`consumed allowance`。风险位为 `[True]`。匿名图中的依据节点为 `chooser=1, when=[19]、object=1, when=[]、chooser=1, when=[19]`，编号只在该图内有效。

除无限额度外，从 sender 到当前 caller 的额度必须足额并在同一交易扣减，才能完成指定转出。

## Backd

报警 `formal-c4-backd--1/39/1`，决定 `ledger credit`。

源码 `protocol/contracts/StakerVault.sol`，SHA-256 `bb265ca4a2cc4d3eb29adedd88b979fd4ec2c84fc2fb8027e79657afb5aa364a`。

```solidity
 149  if (msg.sender == src) {
 150  startingAllowance = type(uint256).max;
 152  startingAllowance = _allowances[src][msg.sender];
 154  require(startingAllowance >= amount, Error.INSUFFICIENT_ALLOWANCE);
 156  uint256 srcTokens = balances[src];
 157  require(srcTokens >= amount, Error.INSUFFICIENT_BALANCE);
 168  balances[src] = srcTokens.uncheckedSub(amount);
 169  balances[dst] = balances[dst] + amount;
 172  if (startingAllowance != type(uint256).max) {
 173  _allowances[src][msg.sender] = startingAllowance.uncheckedSub(amount);
```

冻结图的依据为 无。风险位为 `[True]`。匿名图中的依据节点为 `无`，编号只在该图内有效。

同一转账先检查本人或 src 授予 caller 的额度、验证 src 的余额，同量冲减 src 后增加 dst。一笔从旧持有人转记的余额被单独判为增记。

## Lens

报警 `formal-c4-lens--1/63/0`，决定 `debit`。

源码 `contracts/base/LensBaseERC721.sol`，SHA-256 `788d89e322f2ed69e8d62175f6eb44fa65b2aec1f5bafe703e0f26f258d90a5c`。

```solidity
 224  if (!_isApprovedOrOwner(msg.sender, tokenId)) {
 228  _transfer(from, to, tokenId);
 333  function _isApprovedOrOwner(address spender, uint256 tokenId) internal view virtual returns (bool) {
 337  address owner = ownerOf(tokenId);
 338  return (spender == owner || getApproved(tokenId) == spender || isApprovedForAll(owner, spender));
 413  if (ownerOf(tokenId) != from) {
 426  --_balances[from];
 427  ++_balances[to];
```

冻结图的依据为 `own balance`。风险位为 `[True]`。匿名图中的依据节点为 `object=1, when=[]`，编号只在该图内有效。

先要求当前 caller 为该 tokenId 的 owner 或获批方，随后对同一 tokenId 执行转记。

## BancorNetwork #55

报警 `deployment-2b23f261144abc57--1/22/0`，决定 `destination`。

源码 `BancorNetwork.sol`，SHA-256 `1387f48e59fba6c4707239b4794e890bb4e054cc6fba7976c1010c7f78405b16`。

```solidity
 547  function safeTransferFrom(IERC20Token _token, address _from, address _to, uint256 _value) public {
 548  execute(_token, abi.encodeWithSelector(TRANSFER_FROM_FUNC_SELECTOR, _from, _to, _value));
```

冻结图的依据为 `payment origin`。风险位为 `[True]`。匿名图中的依据节点为 `chooser=1, when=[]`，编号只在该图内有效。

GT 55 覆盖包装器可由外部调用者提供 token、from 和 destination，再按原值编码 transferFrom。对 BancorNetwork 的 ERC20 allowance 没有约束真正触发转账的人。
