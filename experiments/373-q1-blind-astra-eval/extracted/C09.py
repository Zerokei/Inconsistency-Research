from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C09", caller="U", contracts=("S",), users=("from", "bridgeBurnAddress"))
    b.require_flag("amount > 0")  # MainContractFlattened.sol:1736，题定路径
    b.require_flag("_isExcluded[from]", False)  # MainContractFlattened.sol:1505
    b.require_flag("_isExcluded[bridgeBurnAddress]", False)  # MainContractFlattened.sol:1505
    # 第 1737 行指定免手续费。第 1547–1548 行的成对记账对应完整的 amount。
    b.add_transfer_from(
        "from", "bridgeBurnAddress", asset="ERC20(S)", amount="amount",
        satisfies_price=None, source_ref="MainContractFlattened.sol:1547",
    )
    return b
