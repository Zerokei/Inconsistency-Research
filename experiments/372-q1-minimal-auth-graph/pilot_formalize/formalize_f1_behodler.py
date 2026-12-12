from q1_graph import Q1GraphBuilder


def build_s01() -> Q1GraphBuilder:
    """押金为正且调用成功的路径。target 是押金记录的索引。"""
    b = Q1GraphBuilder(
        "FlashGovernanceArbiter.assertGovernanceApproved",
        caller="U", contracts=("S",), users=("sender",),
    )
    b.add_transfer_from(
        "sender", "S",
        asset="flashGovernanceConfig.asset",
        amount="flashGovernanceConfig.amount",
        source_ref="FlashGovernanceArbiter.sol:1861",
    )
    b.require_flag("transferFrom returned true")  # source_ref="FlashGovernanceArbiter.sol:1861"
    b.require_flag(
        "pendingFlashDecision[target][sender].unlockTime < block.timestamp"
    )  # source_ref="FlashGovernanceArbiter.sol:1862"
    b.require_flag(
        "emergency || (block.timestamp - security.lastFlashGovernanceAct > security.epochSize)"
    )  # source_ref="FlashGovernanceArbiter.sol:1865"
    return b
