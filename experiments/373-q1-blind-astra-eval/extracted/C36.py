from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C36", caller="U", contracts=("S", "gamma"))
    b.require_flag("_amount > 0")  # xGamma.sol:740，指定的正额质押路径
    b.require_flag("totalShares > 0 && totalGamma > 0")  # xGamma.sol:743，已有质押池
    b.require_flag("_amount * totalShares fits uint256")  # xGamma.sol:199
    b.require_flag("what > 0")  # xGamma.sol:746，整数除法后仍铸造正额份额
    b.require_neq("U", "address(0)")  # xGamma.sol:648
    b.require_flag("_totalSupply + what fits uint256")  # xGamma.sol:652，检查在第 144 行
    b.require_flag("_balances[U] + what fits uint256")  # xGamma.sol:653，检查在第 144 行
    b.add_mint("U", src="S", asset="ERC20(S)", amount="what", source_ref="xGamma.sol:747")
    b.add_transfer_from("U", "S", asset="ERC20(gamma)", amount="_amount", source_ref="xGamma.sol:749")
    return b
