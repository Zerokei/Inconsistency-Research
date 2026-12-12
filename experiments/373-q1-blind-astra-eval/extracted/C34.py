from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C34", caller="U", contracts=("S", "path[0]", "path[0].underlying()"))
    b.require_flag("amountIn > 0")  # 第 483 行参数，题设路径条件
    b.require_flag("enableSwapTrade")  # AnyswapV6Router.sol:220
    b.require_flag("deadline >= block.timestamp")  # AnyswapV6Router.sol:225
    b.require_flag("path[0].underlying().isContract()")  # AnyswapV6Router.sol:198
    b.require_flag("transferFrom call succeeded")  # AnyswapV6Router.sol:202
    b.require_flag("returndata.length == 0 || abi.decode(returndata, (bool))")  # AnyswapV6Router.sol:204–206
    b.add_transfer_from(
        "U", "path[0]", asset="ERC20(path[0].underlying())", amount="amountIn",
        source_ref="AnyswapV6Router.sol:490",
    )
    # 第 491 行的 depositVault 仅有接口声明，无法从本文件确认其记账效果。
    b.add_burn("U", asset="ERC20(path[0])", amount="amountIn", source_ref="AnyswapV6Router.sol:492")
    return b
