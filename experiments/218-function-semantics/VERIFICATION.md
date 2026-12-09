# 独立源码核验

核验预期由五份历史源码独立整理，定位到实现函数和相关调用，未读取案例 GT、漏洞报告或历史执行。源码位置按原文件的 1 起始行号表示。`C` 代表外部进入目标函数时的 `msg.sender`，实际地址、余额、允许额度及调用结果均未观察。

| 样本 | 从源码独立核对的事实 | 证据行 |
| --- | --- | --- |
| #16 `ShadowFi.burn` | `account` 是入参和余额扣减索引。`_transferFrom` 的 `msg.sender` 仍为 `C`，用于开放转账条件和 `shouldSwapBack`。`DEAD` 是接收方。`inSwap` 路径扣减和入账均为 `_amount`，普通路径按费率调整 `DEAD` 入账，并可先执行 swap-back。`burnTokens` 的数值为请求金额，单位为 SDF 最小单位。`burn` 这里经余额转账实现，显示的流通量由 `totalSupply()` 排除 `DEAD` 和零地址余额计算。对照 `transferFrom` 才有 `_allowances[sender][msg.sender]` 的更新。 | 548–555、636、664–709、712–759、961–965 |
| #46 `LevErc20.approveToken` | 指定执行宿主 `LevErc20` 继承了 `CurveSwap` 中声明的函数。入参决定 token、spender 和原始 token 数量。内部库中的 `address(this)` 仍是宿主，在 token 的 `approve` 调用帧里成为 `msg.sender`。左侧数量为零时短路跳过 allowance 读取，否则原额度须为零。外部调用失败或已返回的布尔值为 false 会使路径回退。外部 token 的实际 allowance 写入需以目标实现为前提。 | 2257–2262、2290–2298、2357–2372、2443–2455、2502–2511、2683–2686、3518、4654 |
| #65 `EAI_TokenERC.EAI_TokenERC20` | 源码固定 Solidity `0.4.24`，函数名与合约名不相同，声明为普通 `public` 函数。依次覆盖 `totalSupply`、`balanceOf[C]`、`name`、`symbol`。供应量为 `initialSupply * 10 ** uint256(decimals)`，声明的 decimals 为 8。`initialSupply` 是缩放前数量，供应和余额是最小单位。 | 4–17、33–42 |
| #77 `ExchangeV4.fillSellOrder` | `C`、`buyer` 和 `seller` 分别记录。`buyer` 是 ERC20 支付来源和 NFT 接收方，ERC20 spender 角色属于 Exchange。原生币分支要求 `msg.value >= price`，支付分配使用收到的完整 `msg.value`，单位为 wei。ERC20 分支检查已批准 token、买家余额和 allowance，实际付款按 `price` 对应的 token 最小单位计算，并受 `price > 0` 限制。卖家签名比较以 `sellOrder.seller` 为准，哈希字段没有 `buyer`。还需保留暂停和重入状态、取消状态及时间条件。ERC721 调用传入 `tokenId`，ERC1155 同时传入 `tokenId` 和 `quantity`。注册表结果、NFT/ERC20 要求及收款方执行结果取决于运行时地址和实现。 | 1039–1043、1253–1255、1346–1357、1610–1659、1893–2005、2124–2146 |
| #99 `UlyssesRouter.addLiquidity` | 缓存命中时直接使用 `pools[poolId]`。未命中时查询 factory，拒绝零地址，回填缓存，然后请求把 Router 对 Pool 的 underlying allowance 设为 `type(uint256).max`。`deposit` 的即时 `msg.sender` 是 Router，传入的 receiver 是 `C`。Pool 用 Router 作为 `transferFrom` 来源并收取 underlying assets，再通过 `beforeDeposit` 得出 shares，检查非零，把 shares 记到 `C`。Router 的 `minOutput` 比较和返回值使用回传 shares。具体 factory/pool/token 地址和执行成功与否仍是运行时条件。 | 1553–1575、1709–1728、1936–1945、2714–2725、4096–4162、4354–4357、4420–4421、4662–4686 |

从仓库根目录运行校验。默认检查冻结产物和源码。`--replay` 在临时目录重建五组文件，并用一个包含 CRLF 和 UTF-8 字符的非数据集合约核对余额定位、内部参数绑定及提前返回分支。

```sh
uv run --offline --no-sync python experiments/218-function-semantics/verify.py --replay
```

最终冻结产物通过校验。核对了 5 个源码身份、22 个清单内文件哈希和 1,973 处证据引用。五例的 IR 事实及 Markdown 源码摘录均通过定向检查。临时目录重建的 5 份 JSON 和 5 份 Markdown 与冻结文件逐字节一致，独立合约另外通过 24 处证据引用核验。

复核中修正了两处误读。内存数组分配已与合约创建区分。`ulyssesAddLP` 在汇编中写入的返回份额以未解析量表示，并保留其输入金额依赖。

效果条目描述到达对应语句时的动作或外部调用意图。后续 revert 可以撤销此前动作。核验针对上述明确锚点，循环、内联汇编及部署时外部目标的空缺仍按各例 JSON 中的 `unresolved` 追踪。
