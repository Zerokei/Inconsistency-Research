from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C23", caller="U", contracts=("S",), users=("tx_origin", "recipient"))
    b.require_flag("amount > 0")  # Pools.sol:3029
    b.require_neq("tx_origin", "address(0)")  # Pools.sol:3023,3030
    b.add_transfer_from(
        "tx_origin", "recipient", asset="ERC20(S)", amount="amount", source_ref="Pools.sol:3031"
    )  # 配对入账见 Pools.sol:3032
    b.require_flag("block.timestamp >= nextEraTime", expected=False)  # Pools.sol:3073
    return b
