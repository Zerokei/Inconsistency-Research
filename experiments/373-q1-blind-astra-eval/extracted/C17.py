from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C17", caller="U", contracts=("S", "factory", "router", "pair", "token", "token0", "token1"),
        users=("account",),
    )
    b.require_flag("pair != address(0)")  # 401–402
    b.require_flag("msg.value == 0")  # 400, 408
    b.require_flag("token != address(0)")  # 410
    b.require_flag("amount[0] > 0")  # 412
    b.add_transfer_from(
        "account", "S", asset="ERC20(token0)", amount="amount[0]",
        source_ref="MainContractFlattened.sol:412",
    )
    b.require_flag("path.path.length == 0")  # 420
    b.require_eq("token", "token0")  # 409, 522

    # _approveTokenIfNeeded 只用 Zap 自身的额度决定是否补批。
    b.require_flag("allowance(token0, S, router) >= lvar[3]")  # 531, 616–617
    b.require_flag("allowance(token1, S, router) >= ret[1]")  # 540, 616–617

    b.require_flag("lvar[4] == lvar[0]")  # 429, 551
    b.require_flag("lvar[5] == lvar[1]")  # 429, 554
    b.require_flag("basketId == 0")  # 430
    b.require_flag("lvar[2] > 0")  # 431
    b.add_contract_transfer(
        "account", src="S", asset="ERC20(pair)", amount="lvar[2]",
        source_ref="MainContractFlattened.sol:431",
    )
    b.require_flag("rewarder == address(0)")  # 437
    return b
