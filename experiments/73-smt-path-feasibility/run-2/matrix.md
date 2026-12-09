# 92 条冻结路径逐项对照

位置沿用实验 71 冻结源码行号。局部相容表示必要条件在抽象中相容，部署和完整执行仍待确认。源码哈希、各帧、约束与实参绑定保存在同目录的 results.json.gz 中。

| 项目 | 入口 | 调用点行号（按帧顺序） | SMT 筛选 | 事后对照 | 原因 | 路径 ID 前缀 |
|---|---|---|---|---|---|---|
| 88mph / NFT | `safeTransferFrom(address,address,uint256)` | 593 → 610 → 627 → 765 | 未知 | 未标注 | no_represented_guard | `09d881f0bd64f197` |
| 88mph / NFT | `safeTransferFrom(address,address,uint256,bytes memory)` | 610 → 627 → 765 | 未知 | 未标注 | no_represented_guard | `276828fb3d5dde19` |
| 88mph / NFT | `mint(address,uint256)` | 1082 → 664 → 680 → 765 | 未知 | 未标注 | no_represented_guard | `f077b29be235b5dc` |
| ALP / StableCoinVault | `deposit(DepositData calldata)` | 4040 → 4201 → 4339 → 404 → 440 | 局部相容 | 未标注 | compatible_necessary_conditions | `0efd57e4f623d049` |
| ALP / StableCoinVault | `deposit(DepositData calldata)` | 235 → 396 → 540 | 未知 | 未标注 | source_frontend | `3ce9d6f62fee1b39` |
| ALP / StableCoinVault | `rescueFundsWithHexData(address payable,uint256,bytes memory)` | 3553 | 局部相容 | 未标注 | compatible_necessary_conditions | `50decf38110acf1e` |
| ALP / StableCoinVault | `redeem(RedeemData calldata)` | 261 → 457 → 540 | 未知 | 未标注 | source_frontend | `6c8c7457371fa4ca` |
| ALP / StableCoinVault | `_swap(IERC20,bytes memory)` | 4339 → 404 → 440 | 未知 | 未标注 | no_represented_guard | `6ff4464ddb7e19d3` |
| ALP / StableCoinVault | `deposit(DepositData calldata)` | 4040 → 4201 → 4345 | 局部相容 | 未标注 | compatible_necessary_conditions | `8f787fd381cd2e43` |
| ALP / StableCoinVault | `_swap(IERC20,bytes memory)` | 4345 | 未知 | 未标注 | no_represented_guard | `9a2c2070253d1bc7` |
| ALP / StableCoinVault | `claim(ClaimData memory,bool)` | 4106 → 4291 → 4326 → 4345 | 局部相容 | 未标注 | compatible_necessary_conditions | `9b5c8583c3ce8818` |
| ALP / StableCoinVault | `rescueFundsWithHexData(address payable,uint256,bytes memory)` | 583 | 未知 | 未标注 | source_frontend | `9d69de7c3f84b910` |
| ALP / StableCoinVault | `rescueFundsWithHexData(address payable,uint256,bytes memory)` | 4388 | 局部相容 | 未标注 | compatible_necessary_conditions | `b2bb9e178875b77b` |
| ALP / StableCoinVault | `_swap(IERC20,bytes memory)` | 540 | 未知 | 登记业务分支 | source_frontend | `d956570649292b09` |
| ALP / StableCoinVault | `redeem(RedeemData calldata)` | 4066 → 4262 → 4345 | 局部相容 | 未标注 | compatible_necessary_conditions | `f71de91007149953` |
| ALP / StableCoinVault | `deposit(DepositData calldata)` | 4041 → 4225 → 404 → 440 | 局部相容 | 未标注 | compatible_necessary_conditions | `f74484462ab0c56d` |
| ALP / StableCoinVault | `claim(ClaimData memory,bool)` | 301 → 486 → 521 → 540 | 未知 | 未标注 | source_frontend | `f87e2fd050c0ead4` |
| Carrot Token | `transReward(bytes memory)` | 1406 → 1123 → 1172 | 未知 | 登记业务分支 | no_represented_guard | `0a2782f2f9d5af18` |
| Centrifuge | `burn(address,uint256)` | 319 | 未知 | 未标注 | source_frontend | `5c937f649ffa8250` |
| Centrifuge | `mint(address,uint256)` | 314 | 未知 | 未标注 | source_frontend | `61dee7a4fcc66cd1` |
| Centrifuge | `approve(address,uint256)` | 308 | 未知 | 未标注 | source_frontend | `8feba815d27f79ed` |
| Centrifuge | `transfer(address,uint256)` | 302 | 未知 | 未标注 | source_frontend | `bb262ca2ce5da2f2` |
| Centrifuge | `transferFrom(address,address,uint256)` | 296 | 未知 | 未标注 | source_frontend | `fa831325e6c65294` |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` | 541 → 366 → 28 → 70 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `1427899bd3b3d4dd` |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` | 541 → 366 → 28 → 65 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `31ff4eec23b0b9ad` |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` | 340 → 366 → 28 → 70 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `567872b7413969e1` |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` | 340 → 376 → 28 → 65 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `8bdf63c7cd98a86b` |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` | 541 → 366 → 28 → 52 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `8e0b07c544b571f9` |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` | 541 → 376 → 28 → 52 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `ad3174d70b3b4489` |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` | 340 → 376 → 28 → 70 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `b9d6ecf6b4966335` |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` | 541 → 376 → 28 → 70 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `bdeb9bb456ad6674` |
| Decent · UTB | `receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable)` | 541 → 376 → 28 → 65 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `ca554aaed5a0dbb7` |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` | 340 → 366 → 28 → 65 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `d33fbc15d1badc07` |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` | 340 → 366 → 28 → 52 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `dc8618a53cc51232` |
| Decent · UTB | `swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata)` | 340 → 376 → 28 → 52 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `f77cb3e32d00cb0d` |
| Maia DAO · 2023-09 | `call(Call [ ] calldata)` | 1983 | 未知 | 未标注 | no_represented_guard | `48363315559dc2b2` |
| Maia DAO · 2023-09 | `call(Call [ ] calldata)` | 1800 | 未知 | 未标注 | no_represented_guard | `a518dab568f101a9` |
| Maia DAO · 2023-09 | `payableCall(PayableCall [ ] calldata)` | 2010 | 未知 | 未标注 | no_represented_guard | `d42acb627e918ec6` |
| Maia DAO · 2023-09 | `payableCall(PayableCall [ ] calldata)` | 1827 | 未知 | 登记业务分支 | no_represented_guard | `e95854464ab5f853` |
| MinterProxyV2 · Chainge Finance | `swap(address,uint256,address,address,address,uint256,bytes calldata,bytes calldata)` | 709 → 223 | 局部相容 | 未标注 | compatible_necessary_conditions | `02244ffc70269fd7` |
| MinterProxyV2 · Chainge Finance | `vaultInAndCall(uint256,address,address,bool,uint256,address,address,uint256 [ ] memory,bytes calldata)` | 881 → 922 → 223 | 局部相容 | 未标注 | compatible_necessary_conditions | `43e3b929ab91d7e0` |
| MinterProxyV2 · Chainge Finance | `vaultInAndCall(uint256,address,address,bool,uint256,address,address,uint256 [ ] memory,bytes calldata)` | 881 → 928 → 196 → 223 | 局部相容 | 未标注 | compatible_necessary_conditions | `86c8921f1d7b890e` |
| MinterProxyV2 · Chainge Finance | `swap(address,uint256,address,address,address,uint256,bytes calldata,bytes calldata)` | 723 → 196 → 223 | 局部相容 | 登记业务分支 | compatible_necessary_conditions | `a95f5e5801409f22` |
| MinterProxyV2 · Chainge Finance | `call(address,bytes calldata)` | 970 | 未知 | 未标注 | no_represented_guard | `c267e7791eca9d13` |
| Olas | `onTokenBridged(address,uint256,bytes calldata)` | 677 → 345 → 264 | 未知 | 未标注 | no_represented_guard | `0aa5b03c1f8c4f2f` |
| Olas | `receiveMessage(bytes memory)` | 663 → 345 → 264 | 未知 | 未标注 | no_represented_guard | `a754d201fe2ee3f8` |
| Olas | `processDataMaintenance(bytes memory)` | 421 → 264 | 未知 | 未标注 | no_represented_guard | `d35289f4b9bdd383` |
| Pickle Finance / ControllerV4 | `add_liquidity(address,bytes4,uint256,uint256,address)` | 52 | 未知 | 未标注 | source_frontend | `6d92c7e323f6778c` |
| PoolTogether Draw Auction | `relay(IRngAuctionRelayListener,address)` | 39 | 未知 | 未标注 | source_frontend | `eeb1764b501f0f37` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3668 → 4156 → 4253 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `06a406f34d7025eb` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3771 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `0f8622d1a0219f98` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3754 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `16246504c6d0c676` |
| Revert Lend | `swap(SwapParams calldata)` | 3860 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `16d2d98e051ad17c` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3754 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `1a1dd36774bca8c1` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3668 → 4156 → 4258 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `1adaf901fd7235d4` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3668 → 4156 → 4258 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `3a30325601a6dddb` |
| Revert Lend | `swapAndIncreaseLiquidity(SwapAndIncreaseLiquidityParams calldata)` | 4010 → 4186 → 4253 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `3d7bdc05a585b660` |
| Revert Lend | `swapAndIncreaseLiquidity(SwapAndIncreaseLiquidityParams calldata)` | 4010 → 4186 → 4258 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `3f6ae070b17d3362` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3595 → 4186 → 4258 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `48f641f034405c77` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3595 → 4186 → 4253 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `496b9f95f9abe67a` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3595 → 4186 → 4245 → 3369 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `49f7167b1b2a0d99` |
| Revert Lend | `swapAndIncreaseLiquidity(SwapAndIncreaseLiquidityParams calldata)` | 4010 → 4186 → 4234 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `537a615ab2feab13` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3668 → 4156 → 4258 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `66a73f3614a38d44` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3595 → 4186 → 4245 → 3369 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `6a89082f26200eb8` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3771 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `716ab468149bcff3` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3595 → 4186 → 4245 → 3369 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `75f6804b75da17f4` |
| Revert Lend | `swapAndMint(SwapAndMintParams calldata)` | 3947 → 4156 → 4234 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `79b7cdf9d22e8231` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3668 → 4156 → 4253 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `7c932c4efbd1f1ff` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3668 → 4156 → 4245 → 3369 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `7ff3beea6269c148` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3595 → 4186 → 4253 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `8a3a284786fd2881` |
| Revert Lend | `swapAndMint(SwapAndMintParams calldata)` | 3947 → 4156 → 4258 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `8ddfc3ec6d6aa2ad` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3754 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `95faacd8078b4510` |
| Revert Lend | `swapAndMint(SwapAndMintParams calldata)` | 3947 → 4156 → 4253 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `a8044cdcfdd9a114` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3668 → 4156 → 4253 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `ad3b0cbc8d4533ca` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3595 → 4186 → 4234 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `b189d49dbe3fc206` |
| Revert Lend | `swapAndMint(SwapAndMintParams calldata)` | 3947 → 4156 → 4245 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `b767ce78f1f83051` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3595 → 4186 → 4258 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `b9c450357fb23e36` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3668 → 4156 → 4234 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `bb61e5573a8afef7` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3595 → 4186 → 4234 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `c64c31358406553b` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3668 → 4156 → 4234 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `c65ca9ed5e547ca8` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3595 → 4186 → 4253 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `c785f88053de5f73` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3668 → 4156 → 4245 → 3369 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `d0e5ab643bc92bcb` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3595 → 4186 → 4258 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `d44abfb08a5a9def` |
| Revert Lend | `swapAndIncreaseLiquidity(SwapAndIncreaseLiquidityParams calldata)` | 4010 → 4186 → 4245 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `e085051eb2e3a33d` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3595 → 4186 → 4234 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `e6c33570e225677a` |
| Revert Lend | `execute(uint256,Instructions memory)` | 3668 → 4156 → 4234 → 3369 | 证明不可达 | 已知不可达 | explicit_assertion_proof | `f7d385fef0a9bb37` |
| Revert Lend | `executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32)` | 3554 → 3668 → 4156 → 4245 → 3369 | 局部相容 | 相容兄弟分支 | compatible_necessary_conditions | `f9f1d3967415fb26` |
| Revert Lend | `onERC721Received(address,address,uint256,bytes calldata)` | 3820 → 3771 → 3369 | 局部相容 | 未标注 | compatible_necessary_conditions | `fb6ac8975bf7c485` |
| TIME / TokenERC20 | `execute(ForwardRequest calldata,bytes calldata)` | 367 | 未知 | 未标注 | no_represented_guard | `70d97682261b8a87` |
| Vader V2 | `executeTransaction(address,uint256,string memory,bytes memory,uint256)` | 10954 | 未知 | 未标注 | no_represented_guard | `efe4bd2b32698ae1` |
| Yield | `batch(PoolDataTypes . Operation [ ] calldata,bytes [ ] calldata)` | 5981 → 6049 | 局部相容 | 登记业务分支 | compatible_necessary_conditions | `223dc02014db992b` |
| Yield | `batch(Operation [ ] calldata,bytes [ ] calldata)` | 2403 → 2790 | 局部相容 | 未标注 | compatible_necessary_conditions | `5d29e3acad7ca84e` |
