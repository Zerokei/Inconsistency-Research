from q1_graph import Q1GraphBuilder


def build_f3() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "AnyswapV4Router.anySwapOutExactTokensForNativeUnderlyingWithPermit",
        caller="U", contracts=("S", "path[0]", "_underlying"), users=("from",),
    )
    b.require_flag("deadline >= block.timestamp")  # 第 190 行，入口第 494 行
    b.require_flag("amountIn > 0")  # 指定路径条件，参数见第 485 行
    b.add_external_permit(
        "from", spender="S", asset="ERC20(_underlying)", amount="amountIn",
        source_ref="MainContractFlattened.sol:496",
    )
    b.add_transfer_from(
        "from", "path[0]", asset="ERC20(_underlying)", amount="amountIn",
        source_ref="MainContractFlattened.sol:497",
    )
    b.require_flag("success && (data.length == 0 || abi.decode(data, (bool)))")  # 第 142 行
    # 第 498 行调用 depositVault(amountIn, from)。第 161 行仅有接口声明，内部记账未知。
    b.add_burn(
        "from", asset="ERC20(path[0])", amount="amountIn",
        source_ref="MainContractFlattened.sol:499",
    )
    return b
