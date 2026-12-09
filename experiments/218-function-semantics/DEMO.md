# 函数源码与 IR 演示

每例的 Markdown 从入口定义开始，并在后面逐处配对 Solidity 摘录和对应 IR。`frame`、`condition`、`effect` 行分别引用 JSON 中的调用帧、条件和效果。源码位置使用 1 起点行号和原始 UTF-8 文件内的半开字节区间。Markdown 优先展示资产动作、账本写入和入口附近的条件，每例最多选 14 处位置。JSON 保留分析预算内生成的全部事实及未解析边界。

| 入口 | 源码与 IR | 机器可读 IR |
| --- | --- | --- |
| 016 `ShadowFi.burn(address,uint256)` | [对照](results/016-shadowfi.md) | [JSON](results/016-shadowfi.json) |
| 046 `LevErc20.approveToken(address,address,uint256)`，声明于 `CurveSwap` | [对照](results/046-curve-swap.md) | [JSON](results/046-curve-swap.json) |
| 065 `EAI_TokenERC.EAI_TokenERC20(uint256,string,string)` | [对照](results/065-eai.md) | [JSON](results/065-eai.json) |
| 077 `ExchangeV4.fillSellOrder(...)` | [对照](results/077-exchange-v4.md) | [JSON](results/077-exchange-v4.json) |
| 099 `UlyssesRouter.addLiquidity(uint256,uint256,uint256)` | [对照](results/099-ulysses.md) | [JSON](results/099-ulysses.json) |

## 五个对照摘录

以下每对代码块给出源文件片段和对应 JSON 记录的字段节选。

### 016 · `ShadowFi` 的余额扣减与入账

L702–L703 的源码位于 `_basicTransfer`。这条内部调用路径把入口参数 `account` 绑定给 `sender`，把 `DEAD` 绑定给 `recipient`。

```solidity
_balances[sender] = _balances[sender].sub(amount, "Insufficient Balance");
        _balances[recipient] = _balances[recipient].add(amount);
```

```text
effect:1 state_write operation=subtract target=_balances[account] delta=_amount
effect:2 state_write operation=add target=_balances[DEAD] delta=_amount
effect:60 balance_movement from=account to=DEAD debit_amount=_amount credit_amount=_amount
```

### 046 · `LevErc20` 的额度请求

L2455 是额度请求的编码证据。`owner` 来自执行宿主，`spender` 和数量来自入口参数。

```solidity
abi.encodeWithSelector(token.approve.selector, spender, value)
```

```text
effect:2 allowance_grant_intent confidence=resolved_abi_selector_intent
  asset=token owner=address(this) spender=spender amount=_amount
```

### 065 · `EAI_TokenERC` 的供应与余额覆盖

L39 的余额写入读取 L38 刚赋值的 `totalSupply`。

```solidity
balanceOf[msg.sender] = totalSupply
```

```text
effect:2 state_write operation=set target=balanceOf[msg.sender] value=totalSupply
effect:6 supply_and_balance_set receiver=msg.sender
  supply_value=(initialSupply * (10 ** uint256(decimals))) balance_value=totalSupply
```

### 077 · `ExchangeV4` 的 ERC-20 付款角色

L1395 是付款调用的编码证据。卖方收款这一路的 `from` 绑定给 `buyer`，调用 token 的 `operator` 是交易所。

```solidity
abi.encodeWithSelector(token.transferFrom.selector, from, to, value)
```

```text
effect:26 asset_transfer_intent family=erc20 asset=paymentERC20
  operator=address(this) from=buyer to=seller
```

### 099 · `UlyssesRouter` 的资产输入与份额接收者

L4683 进入 Pool 时，Pool 看到的即时调用者是 Router，显式传入的份额接收者来自入口调用者。

```solidity
ulysses.deposit(amount, msg.sender)
```

```text
effect:5 share_deposit_intent vault=getUlyssesLP(poolId)
  caller=address(this) assets=amount share_receiver=msg.sender
```

## 离线重建

从仓库根目录运行，输出到独立目录。需要 Node.js、`uv` 和本地 solc-js。其中 0.8 系列沿用[实验 16 的包锁](../16-gt-evidence-sufficiency-audit/environment/solcjs/package-lock.json)，0.4.24 沿用[实验 17 的包锁](../17-generic-expansion-validation/environment/solcjs/package-lock.json)。五例的 solc 版本、原始源码 SHA-256、registry 与展开预算见[实验清单](manifest.json)。

首次准备编译器时，在上述两个包锁所在目录各执行一次 `npm ci`。编译器准备好后，重建命令可全程离线运行。

```sh
uv run --offline --no-sync python experiments/218-function-semantics/demo.py \
  --output-dir /tmp/semantics-218
```

加 `--case 16` 可只跑一例。可重复传 `--case`。重建目录里若存在同名而字节不同的产物，命令会报错。

已有单文件 Solidity 源码时，可指定执行宿主与入口的规范签名。CLI 优先选择符合 pragma 的本地 solc，也可用 `--compiler` 显式指定。这个入口支持无需外部 import 的 UTF-8 源码。

```sh
uv run --offline --no-sync python experiments/218-function-semantics/demo.py \
  --source experiments/215-entitlement-credit/controls.sol \
  --contract CommunityClaim --signature 'claim()' --output-dir /tmp/semantics-custom
```
