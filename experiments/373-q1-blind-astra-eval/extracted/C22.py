from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C22", caller="U", contracts=("S",), users=("member", "token"))
    b.require_flag("units > 0")  # Pools.sol:746，指定路径的输入条件
    b.add_transfer_from(
        "member",
        "U",
        asset="PoolUnits(token)",
        amount="units",
        satisfies_price=None,
        source_ref="Pools.sol:747",  # 第 748 行将同额份额记入 U
    )
    return b
