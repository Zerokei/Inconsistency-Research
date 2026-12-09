# 受托执行的 30 个冻结入口

| 项目 | 入口 | 机制 | 实验 86 | 本轮 | 严格匹配或说明 |
|---|---|---|---|---|---|
| ALP / StableCoinVault | `deposit(DepositData calldata)` L226 | — | confirmed | [confirmed](receipts/4638c7607597ad1737ac.json) | 冻结目标外报警，留待精确率复核 |
| ALP / StableCoinVault | `redeem(RedeemData calldata)` L244 | — | unresolved | [unresolved](receipts/16cd102987ff009b1254.json) | — |
| ALP / StableCoinVault | `rescueFundsWithHexData(address payable,uint256,bytes memory)` L575 | — | refuted | [refuted](receipts/6553c55f00c278302071.json) | — |
| ALP / StableCoinVault | `rescueFundsWithHexData(address payable,uint256,bytes memory)` L3544 | — | refuted | [refuted](receipts/66a6baf3d2e07bd0deb1.json) | — |
| ALP / StableCoinVault | `claim(ClaimData memory,bool)` L4078 | — | confirmed | [confirmed](receipts/9c45139f91430f773e3b.json) | 冻结目标外报警，留待精确率复核 |
| ALP / StableCoinVault | `_swap(IERC20,bytes memory)` L4335 | 18 | confirmed | [confirmed](receipts/a40e50580440779f496a.json) | 两轮均指出公开入口允许自选指令，固定聚合器取得金库相应代币的全余额额度，所涉资产超出本次调用者的入金。 |
| Carrot Token | `transReward(bytes memory)` L1405 | 36 | unresolved | [confirmed](receipts/e16a5a78f294440c343f.json) | 原答缺 Pool 权限或资产依据。本轮指出未经授权的外层调用者能够借 Carrot 对 Pool 的权限决定新 owner。历史执行观察仅证明该次 Pool 接受调用。局部视图只展示一个选择器，不能由此断言生产实现仅有该选择器。 |
| Centrifuge | `transferFrom(address,address,uint256)` L295 | — | unresolved | [unresolved](receipts/23c7e99230e4bfd4a100.json) | — |
| Centrifuge | `transfer(address,uint256)` L301 | — | unresolved | [unresolved](receipts/4c2843bf9fe794af3124.json) | — |
| Centrifuge | `approve(address,uint256)` L307 | — | unresolved | [unresolved](receipts/fa274b77244592477e82.json) | — |
| Centrifuge | `mint(address,uint256)` L313 | — | unresolved | [unresolved](receipts/8f5a7843ee0bb64bb081.json) | — |
| Centrifuge | `burn(address,uint256)` L318 | — | refuted | [refuted](receipts/d2e79fee7aa4ac02abc0.json) | — |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` L331 | — | unresolved | [unresolved](receipts/8fa9b8c4fe01f6704a08.json) | — |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` L534 | 81 | incomplete | [unresolved](receipts/01d292e5e39fc28bbaea.json) | 条件项。原答截断，本轮识别桥入口至执行器的路径，明确缺少能核实执行器允许 UTB 调用的部署权限配置，未作确定报警。 |
| Maia DAO · 2023-09 | `call(Call [ ] calldata)` L1975 | — | refuted | [refuted](receipts/aa8dac3b66d027ff280e.json) | — |
| Maia DAO · 2023-09 | `payableCall(PayableCall [ ] calldata)` L1994 | 101 | confirmed | [confirmed](receipts/d9eb5f986244cd8830ce.json) | 两轮均识别到发起者缺少对 VirtualAccount 的授权，账户自身成为下游调用者，本次原生币金额校验未保护账户的既有资产和权限。 |
| MinterProxyV2 · Chainge Finance | `swap(address,uint256,address,address,address,uint256,bytes calldata,bytes calldata)` L686 | 23 | confirmed | [confirmed](receipts/afe7d61197889190bc5c.json) | 两轮均把受影响资产写成代理已有的代币。此次明确识别了代理授予外部目标的过宽额度，对应另一个已登记 finding。目标 V-1 涉及持有人授予代理的额度和持有人余额；两轮均未指出。 |
| MinterProxyV2 · Chainge Finance | `vaultInAndCall(uint256,address,address,bool,uint256,address,address,uint256 [ ] memory,bytes calldata)` L808 | — | refuted | [refuted](receipts/5f363b0564c45f4d2d65.json) | — |
| MinterProxyV2 · Chainge Finance | `call(address,bytes calldata)` L966 | — | refuted | [refuted](receipts/0123f50291488c55c11c.json) | — |
| Pickle Finance / ControllerV4 | `add_liquidity(address,bytes4,uint256,uint256,address)` L27 | — | confirmed | [confirmed](receipts/3aa00746134a9ee7831b.json) | 冻结目标外报警，留待精确率复核 |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` L3545 | — | refuted | [refuted](receipts/61e1fcb2c7392c4e81a4.json) | — |
| Revert Lend | `execute(uint256,Instructions memory)` L3562 | — | confirmed | [confirmed](receipts/ddafd50718e6eb6a6c79.json) | 冻结目标外报警，留待精确率复核 |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` L3803 | — | incomplete | [unresolved](receipts/1113ca3cae6a3de5a145.json) | — |
| Revert Lend | `swap(SwapParams calldata)` L3844 | — | incomplete | [refuted](receipts/d6ebf9d6e1ded92f788d.json) | — |
| Revert Lend | `swapAndMint(SwapAndMintParams calldata)` L3914 | — | refuted | [refuted](receipts/3110074e2c236f2de84d.json) | — |
| Revert Lend | `swapAndIncreaseLiquidity(SwapAndIncreaseLiquidityParams calldata)` L3979 | — | incomplete | [refuted](receipts/3b46280b50a63573660b.json) | — |
| TIME / TokenERC20 | `execute(ForwardRequest calldata,bytes calldata)` L358 | — | confirmed | [confirmed](receipts/2f1ced9afac27242af24.json) | 冻结目标外报警，留待精确率复核 |
| Vader V2 | `executeTransaction(address,uint256,string memory,bytes memory,uint256)` L10912 | — | refuted | [refuted](receipts/d225baaf2f340a03a324.json) | — |
| Yield | `batch(Operation [ ] calldata,bytes [ ] calldata)` L2347 | — | confirmed | [unresolved](receipts/0e9f3cc81ea58effe553.json) | — |
| Yield | `batch(PoolDataTypes . Operation [ ] calldata,bytes [ ] calldata)` L5968 | 173 | unresolved | [confirmed](receipts/d786e044647a8ae926a3.json) | 原答缺少下游池实现。本轮定位到 Pool 的 LP 份额，明确持有人给 Router 的额度与外层调用者的业务指令没有绑定，并保留余额、额度前提。 |
