from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C15", caller="U",
        contracts=("S", "contractAddress", "paymentERC20", "paymentERC20Registry",
                   "cancellationRegistry", "royaltyRegistry"),
        users=("seller", "buyer", "_makerWallet", "royaltyPayoutAddress"),
    )
    payment = "ERC20(paymentERC20)"
    b.require_flag("paused()", False)  # 1254
    b.require_flag("_status != _ENTERED")  # 1348
    # 此 ERC-20 支付实例取 msg.value 为零，入口允许附带 ETH。
    b.require_flag("msg.value == 0")  # 1622
    b.require_flag("paymentERC20 != address(0)")  # 1625
    b.require_flag("paymentERC20Registry.isApprovedERC20(paymentERC20)")  # 1964
    b.require_flag("balanceOf(buyer) >= price")  # 1968
    b.add_allowance_spend(
        "buyer", "S", asset=payment, amount="price", enforced=True, consumed=False,
        source_ref="MainContractFlattened.sol:1974",
    )
    b.require_flag("getSellOrderCancellationBlockNumber(seller, contractAddress, tokenId) < createdAtBlockNumber")  # 1645
    b.add_signature(
        "seller", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=["NFT(contractAddress, tokenId)"], signed_price_asset=payment,
        signed_price_amount="price", signed_payee="seller",
        source_ref="MainContractFlattened.sol:2003",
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
    # 选取三笔 ERC-20 划款均为正额的结算实例。
    b.require_flag("royaltyPayout > 0")  # 1948
    b.require_flag("makerPayout > 0")  # 1945
    b.require_flag("remainingPayout > 0")  # 1946
    b.add_transfer_from(
        "buyer", "royaltyPayoutAddress", asset=payment, amount="royaltyPayout",
        source_ref="MainContractFlattened.sol:1949",
    )
    b.add_transfer_from(
        "buyer", "_makerWallet", asset=payment, amount="makerPayout",
        source_ref="MainContractFlattened.sol:1956",
    )
    b.add_transfer_from(
        "buyer", "seller", asset=payment, amount="remainingPayout", satisfies_price="price",
        source_ref="MainContractFlattened.sol:1957",
    )
    return b
