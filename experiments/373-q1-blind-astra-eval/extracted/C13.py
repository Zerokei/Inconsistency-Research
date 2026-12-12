from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C13", caller="U", contracts=("S", "path[0]", "_underlying"), users=("from",))
    b.require_flag("amountIn > 0")  # MainContractFlattened.sol:485，指定路径
    b.require_flag("deadline >= block.timestamp")  # MainContractFlattened.sol:190
    b.add_external_permit(
        "from", spender="S", asset="ERC20(_underlying)", amount="amountIn",
        source_ref="MainContractFlattened.sol:496",
    )
    b.add_transfer_from(
        "from", "path[0]", asset="ERC20(_underlying)", amount="amountIn",
        source_ref="MainContractFlattened.sol:497",
    )
    b.require_flag("success && (data.length == 0 || abi.decode(data, (bool)))")  # MainContractFlattened.sol:142
    # 第 498 行调用的 depositVault 仅有接口声明（第 161 行），内部记账未知。
    b.add_burn(
        "from", asset="ERC20(path[0])", amount="amountIn",
        source_ref="MainContractFlattened.sol:499",
    )
    return b
