from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C38", caller="U", contracts=("S",), users=("from", "to"))
    b.require_flag("amount > 0")  # ERC20.sol:158，指定路径的输入条件
    b.require_flag("currentAllowance != type(uint256).max")  # ERC20.sol:326
    b.require_flag("currentAllowance >= amount")  # ERC20.sol:327
    b.require_neq("from", "address(0)")  # ERC20.sol:309、223
    b.require_neq("U", "address(0)")  # ERC20.sol:310
    b.add_allowance_spend(
        "from", "U", asset="ERC20(S)", amount="amount", enforced=True,
        consumed=True, source_ref="ERC20.sol:329",  # 经 _approve 在第 312 行写回
    )
    b.require_neq("to", "address(0)")  # ERC20.sol:224
    b.require_flag("fromBalance >= amount")  # ERC20.sol:229
    b.add_transfer_from(
        "from", "to", asset="ERC20(S)", amount="amount", satisfies_price=None,
        source_ref="ERC20.sol:231",  # 第 234 行将同额记入 to
    )
    return b
