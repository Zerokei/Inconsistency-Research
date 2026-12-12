from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    pair = "params.pair"
    recipient = "params.recipient"
    lp = "ERC20(params.pair)"
    b = Q1GraphBuilder(
        "C06", caller="U", contracts=("S", pair, "liquidityManager"),
        users=(recipient,),
    )
    b.require_flag("params.liquidityToMigrate > 0")  # 指定路径，1082
    b.add_transfer_from(
        recipient, pair, asset=lp, amount="params.liquidityToMigrate",
        source_ref="MainContractFlattened.sol:1082",
    )
    # burn 的参数 S 是底层资产接收方。接口未给出实际销毁的 LP 数量。
    b.add_burn(pair, asset=lp, amount="lpBurned", source_ref="MainContractFlattened.sol:1083")
    b.require_flag("safeApprove(params.token0) succeeded")  # 1090, 932–933
    b.require_flag("safeApprove(params.token1) succeeded")  # 1091, 932–933
    b.add_mint(
        recipient, src="liquidityManager", asset="NFT(liquidityManager, lid)",
        amount="1", source_ref="MainContractFlattened.sol:1094",
    )
    b.require_flag("amount0V3 < amount0V2", expected=False)  # 1111
    b.require_flag("amount1V3 < amount1V2", expected=False)  # 1124
    return b
