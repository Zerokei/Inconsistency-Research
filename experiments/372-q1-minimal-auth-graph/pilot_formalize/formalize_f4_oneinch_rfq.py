from q1_graph import Q1GraphBuilder


def build_f4() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "OrderRFQMixin.fillOrderRFQTo (ERC20)",
        caller="U",
        contracts=("S", "order.makerAsset", "order.takerAsset"),
        users=("order.maker", "target", "order.allowedSender"),
    )
    maker_asset = "ERC20(order.makerAsset)"
    taker_asset = "ERC20(order.takerAsset)"

    b.require_flag("flagsAndAmount & _SIGNER_SMART_CONTRACT_HINT != 0", False)  # 3661
    b.require_neq("order.maker", "address(0)")  # 3095
    # 摘要覆盖两侧资产和数量，公开订单的 allowedSender 为零，target 是独立入参。
    b.add_signature(
        "order.maker", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=[maker_asset], signed_caller=None, signed_recipient=None,
        signed_price_asset=taker_asset, signed_price_amount="order.takingAmount",
        signed_payee="order.maker", source_ref="AggregationRouterV5.sol:3665",
    )
    b.require_neq("target", "address(0)")  # 3676
    b.require_eq("order.allowedSender", "address(0)")  # 3681
    b.require_flag("expiration == 0 || block.timestamp <= expiration")  # 3686–3687
    b.require_flag("(invalidator & invalidatorBits) == invalidatorBits", False)  # 3688, 3742
    b.require_flag("(flagsAndAmount & _AMOUNT_MASK) == 0")  # 3694–3699，全额使用订单数量
    b.require_flag("order.makingAmount > 0")  # 3698, 3713
    b.require_flag("order.takingAmount > 0")  # 3699, 3713
    b.require_flag("order.makerAsset == address(_WETH) && (flagsAndAmount & _UNWRAP_WETH_FLAG) != 0", False)  # 3716
    b.add_transfer_from(
        "order.maker", "target", asset=maker_asset, amount="order.makingAmount",
        satisfies_price=None, source_ref="AggregationRouterV5.sol:3723",
    )
    b.require_flag("msg.value == 0")  # 3727, 3732
    b.add_transfer_from(
        "U", "order.maker", asset=taker_asset, amount="order.takingAmount",
        satisfies_price="order.takingAmount", source_ref="AggregationRouterV5.sol:3733",
    )
    return b
