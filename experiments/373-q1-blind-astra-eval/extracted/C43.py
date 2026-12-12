from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C43", caller="U", contracts=("S", "_asset"), users=("receiver",))
    b.require_flag("assets > 0")  # ERC4626.sol:153，指定路径的输入条件
    b.require_flag("assets <= maxDeposit(receiver)")  # ERC4626.sol:154
    b.require_flag("shares > 0")  # ERC4626.sol:156，指定路径的换算结果
    b.add_transfer_from(
        "U", "S", asset="ERC20(_asset)", amount="assets", source_ref="ERC4626.sol:221"
    )
    b.require_neq("receiver", "address(0)")  # ERC20.sol:252
    b.add_mint("receiver", src="S", asset="ERC20(S)", amount="shares", source_ref="ERC4626.sol:222")
    return b
