from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C24", caller="U", contracts=("S",), users=("tx_origin", "recipient"))
    b.require_flag("amount > 0")  # Pools.sol:3568，指定的正额输入
    b.require_neq("tx_origin", "address(0)")  # Pools.sol:3574
    b.require_neq("recipient", "S")  # Pools.sol:3575
    b.require_flag("_fee == 0")  # Pools.sol:3577，选择手续费为零的路径
    b.require_neq("U", "address(0)")  # Pools.sol:3606，_burn(msg.sender, 0) 仍执行检查
    # 第 3576 行扣除的 amount 与第 3582 行记入的 amount 相同。
    b.add_transfer_from(
        "tx_origin", "recipient", asset="ERC20(S)", amount="amount",
        satisfies_price=None, source_ref="Pools.sol:3576",
    )
    b.require_flag("block.timestamp >= nextEraTime", expected=False)  # Pools.sol:3656
    return b
