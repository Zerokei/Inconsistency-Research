from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C26", caller="U", contracts=("S", "wrapper", "nativeAsset", "foreignAsset", "lp"),
        users=("from", "to"),
    )
    b.require_flag("_status != _ENTERED")  # VaderPoolV2.sol:4677
    b.require_flag("lp != address(0)")  # VaderPoolV2.sol:6132
    # 选取已有流动性、两笔入金均为正额的路径。
    b.require_flag("nativeDeposit > 0")  # VaderPoolV2.sol:6140
    b.add_transfer_from("from", "S", asset="ERC20(nativeAsset)", amount="nativeDeposit",
                        source_ref="VaderPoolV2.sol:6140")
    b.require_flag("foreignDeposit > 0")  # VaderPoolV2.sol:6141
    b.add_transfer_from("from", "S", asset="ERC20(foreignAsset)", amount="foreignDeposit",
                        source_ref="VaderPoolV2.sol:6141")
    b.require_flag("totalLiquidityUnits > 0")  # VaderPoolV2.sol:6145
    b.require_flag("liquidity > 0")  # VaderPoolV2.sol:6156
    b.require_flag("reserveNative + nativeDeposit <= type(uint112).max")  # VaderPoolV2.sol:5658
    b.require_flag("reserveForeign + foreignDeposit <= type(uint112).max")  # VaderPoolV2.sol:5659
    b.add_mint("to", src="S", asset="ERC20(lp)", amount="liquidity",
               source_ref="VaderPoolV2.sol:6170")
    return b
