from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C46", caller="U", contracts=("S", "order.makerAsset", "order.takerAsset"),
        users=("order.maker", "target"),
    )
    maker_asset = "ERC20(order.makerAsset)"
    taker_asset = "ERC20(order.takerAsset)"

    b.require_flag("flagsAndAmount & _SIGNER_SMART_CONTRACT_HINT != 0", False)  # 3661
    # 摘要覆盖 order.maker、两种资产及两笔数量（3246–3271）。公开订单允许任意调用者指定 target。
    b.add_signature(
        "order.maker", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=[maker_asset], signed_caller=None, signed_recipient=None,
        signed_price_asset=taker_asset, signed_price_amount="order.takingAmount",
        signed_payee="order.maker", source_ref="AggregationRouterV5.sol:3665",
    )
    b.require_neq("target", "address(0)")  # 3676
    b.require_eq("order.allowedSender", "address(0)")  # 3681
    b.require_flag("expiration == 0 || block.timestamp <= expiration")  # 3687
    b.require_flag("(invalidator & invalidatorBits) != invalidatorBits")  # 3742
    b.require_flag("(flagsAndAmount & _AMOUNT_MASK) == 0")  # 3694–3699
    b.require_flag("order.makingAmount > 0")  # 3698, 3713
    b.require_flag("order.takingAmount > 0")  # 3699, 3713
    b.require_flag("order.makerAsset == address(_WETH) && (flagsAndAmount & _UNWRAP_WETH_FLAG) != 0", False)  # 3716
    b.add_transfer_from(
        "order.maker", "target", asset=maker_asset, amount="order.makingAmount",
        source_ref="AggregationRouterV5.sol:3723",
    )
    b.require_flag("msg.value == 0")  # 3727, 3732
    b.add_transfer_from(
        "U", "order.maker", asset=taker_asset, amount="order.takingAmount",
        satisfies_price="order.takingAmount", source_ref="AggregationRouterV5.sol:3733",
    )
    return b
