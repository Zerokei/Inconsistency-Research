from q1_graph import Q1GraphBuilder


def build_f6() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "AnyswapV6ERC20.transferWithPermit", caller="U", contracts=("S",), users=("target", "to")
    )
    b.require_flag("value > 0")  # 第 437 行的参数，按指定路径取正值
    b.require_flag("block.timestamp <= deadline")  # 第 438 行
    # 第 440–447 行签入 target、to、value、当前 nonce 和 deadline；第 469–470 行校验签名人。
    b.add_signature(
        "target", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=["ERC20(S)"], signed_recipient="to", source_ref="AnyswapV6ERC20.sol:449",
    )
    b.require_flag("to != address(0) || to != address(this)")  # 第 451 行
    b.require_flag("balanceOf[target] >= value")  # 第 453–454 行
    b.add_transfer_from(
        "target", "to", asset="ERC20(S)", amount="value", satisfies_price=None,
        source_ref="AnyswapV6ERC20.sol:456",  # 第 457 行按同额入账
    )
    return b
