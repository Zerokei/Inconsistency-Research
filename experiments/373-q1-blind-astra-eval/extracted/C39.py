from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C39", caller="U", contracts=("S",), users=("account",))
    b.require_flag("amount > 0")  # ERC20BurnableUpgradeable.sol:42，指定路径
    b.require_neq("account", "address(0)")  # ERC20Upgradeable.sol:287, 261
    b.require_neq("U", "address(0)")  # ERC20Upgradeable.sol:288
    b.add_allowance_spend(
        "account", "U", asset="ERC20(S)", amount="amount", enforced=True,
        consumed=True, source_ref="ERC20BurnableUpgradeable.sol:45",
    )
    b.require_flag("accountBalance >= amount")  # ERC20Upgradeable.sol:266
    b.add_burn("account", asset="ERC20(S)", amount="amount", source_ref="ERC20Upgradeable.sol:267")
    return b
