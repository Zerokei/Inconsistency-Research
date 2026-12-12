from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C07", caller="U", contracts=("S", "uniswapV2Router"),
                       users=("sender", "recipient"))
    b.require_flag("lockedAmount > 0", False)  # 2947–2948
    b.require_flag("_isBlacklisted[U]", False)  # 2767, 3525
    b.require_flag("_isBlacklisted[sender]", False)  # 2767, 3526
    b.require_flag("_isBlacklisted[recipient]", False)  # 2767, 3527
    b.require_flag("extcodesize(U) > 0", False)  # 2775–2777, 3528
    b.require_neq("sender", "address(0)")  # 3530
    b.require_neq("recipient", "address(0)")  # 3531
    b.require_flag("amount > 0")  # 3532
    b.require_flag("antiWhaleEnabled", False)  # 3538
    b.require_flag("_isExcludedFromFee[recipient]")  # 3549, 3586–3587
    b.require_flag("contractTokenBalance >= numTokensSellToAddToTreasury", False)  # 3558
    b.require_flag("contractTokenBalance >= numTokensSellToAddToLiquidity", False)  # 3569–3572
    b.require_flag("canTrade")  # 3668
    b.require_flag("_isExcluded[sender]", False)  # 3678
    b.require_flag("_isExcluded[recipient]", False)  # 3678
    # 3672 清空第 0 档费率，3712–3713 的配对记账折合 amount 个 NOVO。
    b.require_flag("_rOwned[sender] >= _values.rAmount")  # 3712
    b.add_transfer_from("sender", "recipient", asset="ERC20(S)", amount="amount",
                        source_ref="MainContractFlattened.sol:3712")
    b.require_neq("recipient", "uniswapV2Router")  # 2966
    return b
