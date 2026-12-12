from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C45", caller="U", contracts=("S",), users=())
    b.require_flag("wad > 0")  # WETH9.sol:38 指定的正额提现路径
    b.require_flag("balanceOf[U] >= wad")  # WETH9.sol:39
    b.add_balance_deduct("U", asset="ERC20(S)", amount="wad", source_ref="WETH9.sol:40")
    b.add_contract_eth_send("U", src="S", amount="wad", source_ref="WETH9.sol:41")
    return b
