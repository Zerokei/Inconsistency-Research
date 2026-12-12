from q1_graph import Q1GraphBuilder


def build_f2() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "ExchangeV4.fillSellOrder (ERC20/ERC721)", caller="U",
        contracts=("S", "paymentERC20", "contractAddress", "paymentERC20Registry",
                   "cancellationRegistry", "royaltyRegistry"),
        users=("seller", "buyer", "royaltyRecipient", "_makerWallet"),
    )
    token = "ERC20(paymentERC20)"
    b.require_flag("paused()", expected=False)  # 1254
    b.require_flag("_status != _ENTERED")  # 1348
    # 选取纯 ERC-20 支付实例，msg.value 为零是路径取值。
    b.require_flag("msg.value == 0")  # 1622
    b.require_flag("paymentERC20 != address(0)")  # 1625
    b.require_flag("paymentERC20Registry.isApprovedERC20(paymentERC20)")  # 1964
    b.require_flag("IERC20(paymentERC20).balanceOf(buyer) >= price")  # 1968
    b.add_allowance_spend(
        "buyer", "S", asset=token, amount="price", enforced=True, consumed=False,
        source_ref="MainContractFlattened.sol:1974",
    )
    b.require_flag(
        "cancellationRegistry.getSellOrderCancellationBlockNumber(seller, contractAddress, tokenId)"
        " < createdAtBlockNumber"
    )  # 1645
    # 摘要字段见 1988–1999，recover 的零地址检查见 916，入口在 1650 强制验签。
    b.add_signature(
        "seller", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=["NFT(contractAddress, tokenId)"], signed_caller=None,
        signed_recipient=None, signed_price_asset=token, signed_price_amount="price",
        signed_payee="seller", source_ref="MainContractFlattened.sol:2004",
    )
    b.require_flag("block.timestamp > startTime")  # 1653
    b.require_flag("block.timestamp < expiration")  # 1656
    b.require_flag("contractAddress.supportsInterface(InterfaceId_ERC721)")  # 2125
    b.add_nft_approval(
        "seller", "S", collection="contractAddress", is_for_all=True, enforced=True,
        source_ref="MainContractFlattened.sol:2129",
    )
    b.add_nft_transfer_from(
        "seller", "buyer", collection="contractAddress", token_id="tokenId",
        source_ref="MainContractFlattened.sol:2134",
    )
    b.require_flag("price > 0")  # 1910
    # 选取三笔支付均为正额的路径。royaltyRecipient 是 1951 的查询结果。
    b.require_flag("royaltyPayout > 0")  # 1948
    b.require_flag("makerPayout > 0")  # 1945, 1956
    b.require_flag("remainingPayout > 0")  # 1946, 1957
    b.add_transfer_from(
        "buyer", "royaltyRecipient", asset=token, amount="royaltyPayout",
        source_ref="MainContractFlattened.sol:1949",
    )
    b.add_transfer_from(
        "buyer", "_makerWallet", asset=token, amount="makerPayout",
        source_ref="MainContractFlattened.sol:1956",
    )
    b.add_transfer_from(
        "buyer", "seller", asset=token, amount="remainingPayout", satisfies_price="price",
        source_ref="MainContractFlattened.sol:1957",
    )
    return b
