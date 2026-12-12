from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    """取出流动性并领取双币，沿不兑换、不解包的成功路径结算。"""
    b = Q1GraphBuilder("C19", caller="U", contracts=("S", "nonfungiblePositionManager"),
                       users=("ownerOf(tokenId)", "instructions.recipient"))

    # 仓位流动性是按 tokenId 计量的账本权益，计量单位不同于 NFT 个数。
    b.require_flag("instructions.liquidity > 0")  # V3Utils.sol:3567,4331
    b.add_balance_deduct("ownerOf(tokenId)", asset="liquidity(tokenId)",
                         amount="instructions.liquidity", source_ref="V3Utils.sol:4332")
    b.require_flag("instructions.feeAmount0 == type(uint128).max")  # V3Utils.sol:3580
    b.require_flag("instructions.feeAmount1 == type(uint128).max")  # V3Utils.sol:3583

    # collect 从该仓位的两项应收款提款到 S。外部接口没有给出实际转账地址。
    b.add_custody_deduct("ownerOf(tokenId)", asset="ERC20(token0)", amount="amount0",
                         source_ref="V3Utils.sol:4345")
    b.add_custody_deduct("ownerOf(tokenId)", asset="ERC20(token1)", amount="amount1",
                         source_ref="V3Utils.sol:4345")
    b.require_flag("balanceAfter0 - balanceBefore0 == amount0")  # V3Utils.sol:4352
    b.require_flag("balanceAfter1 - balanceBefore1 == amount1")  # V3Utils.sol:4355
    b.require_flag("amount0 >= instructions.amountIn0")  # V3Utils.sol:3589
    b.require_flag("amount1 >= instructions.amountIn1")  # V3Utils.sol:3589

    b.require_flag("instructions.whatToDo == WITHDRAW_AND_COLLECT_AND_SWAP")  # V3Utils.sol:3751
    b.require_flag("instructions.targetToken == address(0)")  # V3Utils.sol:3357,3789
    b.require_flag("instructions.unwrap", expected=False)  # V3Utils.sol:4312
    # 两次 _routerSwap 均返回 (0, 0)，两笔正额余款分别进入 _transferToken。
    b.require_flag("amount0 > 0")  # V3Utils.sol:3763
    b.add_contract_transfer("instructions.recipient", asset="ERC20(token0)", amount="amount0",
                            source_ref="V3Utils.sol:4319")
    b.require_flag("amount1 > 0")  # V3Utils.sol:3780
    b.add_contract_transfer("instructions.recipient", asset="ERC20(token1)", amount="amount1",
                            source_ref="V3Utils.sol:4319")
    return b
