from q1_graph import Flag, Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C27", caller="U", contracts=("S", "visr", "vvisr"), users=("from", "to")
    )
    b.require_flag("visrDeposit > 0")  # MainContractFlattened.sol:1616
    b.require_flag("to != address(0)")  # MainContractFlattened.sol:1617
    b.require_neq("to", "S")  # MainContractFlattened.sol:1617
    b.require_flag("from != address(0)")  # MainContractFlattened.sol:1618
    b.require_neq("from", "S")  # MainContractFlattened.sol:1618
    b.require_flag("isContract(from)", expected=False)  # MainContractFlattened.sol:1626
    b.add_transfer_from(
        "from", "S", asset="ERC20(visr)", amount="visrDeposit",
        source_ref="MainContractFlattened.sol:1631",
    )
    b.require_flag("vvisr.owner == S")  # MainContractFlattened.sol:1548
    b.add_mint(
        "to", src="vvisr", asset="ERC20(vvisr)", amount="shares",
        guard=(Flag("shares > 0"),),  # Integer division at line 1623 can yield zero.
        source_ref="MainContractFlattened.sol:1634",
    )
    return b
