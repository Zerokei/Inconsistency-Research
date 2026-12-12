from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C47", caller="U", contracts=("S",), users=("target", "to"))
    b.require_flag("value > 0")  # 指定路径条件，参数见 AnyswapV6ERC20.sol:437
    b.require_flag("block.timestamp <= deadline")  # AnyswapV6ERC20.sol:438
    # 440–447 行的摘要覆盖 target、to、value、nonce 和 deadline。
    # 469–470 行要求恢复出的非零签名人与 target 相等。
    b.add_signature(
        "target",
        enforced=True,
        min_valid_signers=1,
        non_zero_signer=True,
        signed_assets=["ERC20(S)"],
        signed_recipient="to",
        source_ref="AnyswapV6ERC20.sol:449",
    )
    # 第 451 行的析取恒真，to 可以是零地址或 S。
    b.require_flag("balanceOf[target] >= value")  # AnyswapV6ERC20.sol:453–454
    b.add_transfer_from(
        "target", "to", asset="ERC20(S)", amount="value",
        satisfies_price=None, source_ref="AnyswapV6ERC20.sol:456",
    )  # 第 457 行将同额计入 to。
    return b
