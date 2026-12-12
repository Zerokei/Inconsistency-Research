from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C01", caller="U", contracts=("S", "flashGovernanceConfig.asset", "target"), users=("sender",)
    )
    b.require_flag("flashGovernanceConfig.amount > 0")  # 1861，指定路径
    b.add_transfer_from(
        "sender", "S",
        asset="ERC20(flashGovernanceConfig.asset)",
        amount="flashGovernanceConfig.amount",
        source_ref="FlashGovernanceArbiter.sol:1861",
    )
    b.require_flag("transferFrom returned true")  # 1861
    b.require_flag("pendingFlashDecision[target][sender].unlockTime < block.timestamp")  # 1862
    b.require_flag("emergency", expected=False)  # 1865
    b.require_flag("block.timestamp - security.lastFlashGovernanceAct > security.epochSize")  # 1865
    return b
