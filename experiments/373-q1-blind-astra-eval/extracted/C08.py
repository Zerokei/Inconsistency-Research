from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C08", caller="U", contracts=("S",), users=("sender",))
    b.require_flag("waitRelease[sender] > 0")  # MainContractFlattened.sol:211 指定路径
    b.add_balance_deduct(
        "sender", asset="waitRelease", amount="release",
        source_ref="MainContractFlattened.sol:212",
    )
    b.require_flag("_totalRemainCnt >= release")  # MainContractFlattened.sol:213 受检减法
    return b
