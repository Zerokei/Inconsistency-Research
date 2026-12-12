from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C14", caller="U", contracts=("S", "asset"), users=("owner", "receiver"))
    b.require_flag("_status != _ENTERED")  # MainContractFlattened.sol:989
    b.require_flag("assets > 0")  # MainContractFlattened.sol:2354
    b.require_flag("shares > 0")  # MainContractFlattened.sol:2355
    b.require_flag("owner != address(0)")  # MainContractFlattened.sol:1381
    b.require_flag("_balances[owner] >= shares")  # MainContractFlattened.sol:1386
    b.add_burn("owner", asset="ERC20(S)", amount="shares", source_ref="MainContractFlattened.sol:2369")
    b.require_flag("assets <= IERC20Metadata(asset).balanceOf(address(this))")  # MainContractFlattened.sol:2371
    b.add_contract_transfer("receiver", asset="ERC20(asset)", amount="assets", source_ref="MainContractFlattened.sol:2411")
    return b
