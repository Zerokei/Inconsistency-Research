from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    # S 为 LiquidityPool；processDeposit 内的 msg.sender 为 S。
    b = Q1GraphBuilder("C03", caller="U", contracts=("S", "investmentManager", "escrow", "share", "asset"), users=("receiver",))
    b.require_flag("investmentManager.wards[S] == 1")  # InvestmentManager.sol:115
    b.require_flag("assets <= type(uint128).max")  # InvestmentManager.sol:933
    b.require_flag("0 < assets <= orderbook[receiver][S].maxDeposit")  # InvestmentManager.sol:697
    b.require_flag("depositPrice > 0")  # InvestmentManager.sol:702
    # 取正额且 maxMint 足以覆盖本次份额的分支。
    b.require_flag("0 < shares <= orderbook[receiver][S].maxMint")  # InvestmentManager.sol:704,894
    b.add_balance_deduct(
        "receiver", asset="maxDeposit", amount="assets", source_ref="InvestmentManager.sol:892"
    )
    b.add_balance_deduct(
        "receiver", asset="maxMint", amount="shares", source_ref="InvestmentManager.sol:897"
    )
    b.require_flag("share.checkTransferRestriction(S, receiver, 0)")  # InvestmentManager.sol:739
    # 此处经池代理转发到 share；份额已在之前的核准交易中铸给 escrow。
    b.add_transfer_from(
        "escrow", "receiver", asset="ERC20(share)", amount="shares",
        satisfies_price=None, source_ref="InvestmentManager.sol:741",
    )
    return b
