from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C12", caller="U", contracts=("S", "_token"), users=("_from", "_to"))
    b.require_flag("_value > 0")  # 指定路径，第 537 行的入参条件
    b.add_transfer_from(
        "_from", "_to", asset="ERC20(_token)", amount="_value",
        satisfies_price=None, source_ref="MainContractFlattened.sol:538",
    )
    b.require_flag("success")  # MainContractFlattened.sol:562
    b.require_flag("ret[0] != 0")  # MainContractFlattened.sol:567
    return b
