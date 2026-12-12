from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C05", caller="U", contracts=("S",), users=("account", "DEAD"))
    b.require_flag("_amount > 0")  # 961–962，指定路径
    b.require_flag("allowedAddresses[U]", False)  # 673
    b.require_flag("allowedAddresses[DEAD]", False)  # 673
    b.require_flag("block.timestamp > transferBlockTime")  # 674
    b.require_flag("blackList[account]", False)  # 677
    b.require_flag("blackList[DEAD]", False)  # 677
    b.require_flag("inSwap", False)  # 679
    b.require_flag("_amount <= _maxTxAmount || isTxLimitExempt[account]")  # 709
    b.require_flag("shouldSwapBack()", False)  # 683
    b.require_flag("launched()")  # 685
    b.require_flag("_amount <= _balances[account]")  # 79, 687
    b.require_flag("shouldTakeFee(account, DEAD)", False)  # 689
    b.require_flag("_balances[DEAD] + _amount <= type(uint256).max")  # 71, 690
    b.add_transfer_from(
        "account", "DEAD", asset="ERC20(S)", amount="_amount",
        satisfies_price=None, source_ref="MainContractFlattened.sol:690",
    )  # 687 扣款，690 入账
    return b
