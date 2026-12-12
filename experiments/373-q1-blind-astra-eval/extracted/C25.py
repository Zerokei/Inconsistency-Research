from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C25", caller="U", contracts=("S", "Pools"), users=("member",))
    b.require_flag("isBase(collateralAsset)", False)  # Pools.sol:2799
    b.require_flag("Pools.isSynth(collateralAsset)", False)  # Pools.sol:2799
    b.require_flag("isPool(collateralAsset)")  # Pools.sol:2801
    b.require_flag("amount > 0")  # Pools.sol:2802，指定正额路径
    # Router（S）调用 Pools.lockUnits，因而第 748 行的 msg.sender 是 S。
    b.add_transfer_from(
        "member", "S", asset="LP_UNITS(collateralAsset)", amount="amount",
        source_ref="Pools.sol:747",
    )
    return b
