from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C37", caller="U", contracts=("S",), users=("to",))
    b.require_flag("amount > 0")  # ERC20.sol:113，指定的正额路径
    b.require_neq("U", "address(0)")  # ERC20.sol:223
    b.require_neq("to", "address(0)")  # ERC20.sol:224
    b.require_flag("fromBalance >= amount")  # ERC20.sol:228–229
    b.add_transfer_from(
        "U", "to", asset="ERC20(S)", amount="amount", satisfies_price=None,
        source_ref="ERC20.sol:231",  # 配对入账见 ERC20.sol:234
    )
    return b
