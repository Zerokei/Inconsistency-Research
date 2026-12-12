from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C31", caller="U", contracts=("S", "pancakeV2BNBPair", "distributor"), users=("DEAD",)
    )
    b.require_flag("_amount > 0")  # ShadowFi.sol:1002，指定路径
    b.require_flag("allowedAddresses[U] || allowedAddresses[DEAD]", False)  # ShadowFi.sol:681
    b.require_flag("block.timestamp > transferBlockTime")  # ShadowFi.sol:682
    b.require_flag("blackList[U] || blackList[DEAD]", False)  # ShadowFi.sol:685
    b.require_flag("inSwap", False)  # ShadowFi.sol:687
    b.require_neq("U", "pancakeV2BNBPair")  # ShadowFi.sol:689
    b.require_flag("_amount <= _maxTxAmount || isTxLimitExempt[U]")  # ShadowFi.sol:721
    b.require_flag("shouldSwapBack()", False)  # ShadowFi.sol:695
    b.require_flag("launched()")  # ShadowFi.sol:697
    b.require_flag("_balances[U] >= _amount")  # ShadowFi.sol:699
    b.require_flag("shouldTakeFee(U, DEAD)", False)  # ShadowFi.sol:701
    # 第 699 行扣减 U 的余额，第 702 行将同额记入 DEAD。
    b.add_transfer_from("U", "DEAD", asset="ERC20(S)", amount="_amount", source_ref="ShadowFi.sol:702")
    # 第 704–707 行调用外部分红合约，此路径取无正额分红支付的情形。
    return b
