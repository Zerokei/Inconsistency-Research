from q1_graph import Flag, Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C48", caller="U",
        contracts=("S", "contractAddress", "cancellationRegistry", "royaltyRegistry"),
        users=("seller", "buyer", "royaltyPayoutAddress", "_makerWallet"),
    )
    b.require_flag("paused()", expected=False)  # 1254
    b.require_flag("_status != _ENTERED")  # 1348
    b.require_flag("paymentERC20 == address(0)")  # 1625
    b.require_flag("price > 0")  # 指定子路径，price 参数见 1616
    b.require_flag("msg.value >= price")  # 1626
    b.add_eth_payable_in(amount="msg.value", source_ref="MainContractFlattened.sol:1622")
    b.require_flag(
        "cancellationRegistry.getSellOrderCancellationBlockNumber(seller, contractAddress, tokenId) < createdAtBlockNumber"
    )  # 1645
    b.add_signature(
        "seller", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=["NFT(contractAddress, tokenId)"],
        signed_caller=None, signed_recipient=None,
        signed_price_asset="ETH", signed_price_amount="price", signed_payee="seller",
        source_ref="MainContractFlattened.sol:1650",
    )
    b.require_flag("block.timestamp > startTime")  # 1653
    b.require_flag("block.timestamp < expiration")  # 1656
    b.require_flag("contractAddress.supportsInterface(InterfaceId_ERC721)")  # 2125
    b.add_nft_approval(
        "seller", "S", collection="contractAddress", is_for_all=True,
        enforced=True, source_ref="MainContractFlattened.sol:2129",
    )
    b.add_nft_transfer_from(
        "seller", "buyer", collection="contractAddress", token_id="tokenId",
        source_ref="MainContractFlattened.sol:2134",
    )
    # 1925–1927 按 msg.value 分账；每条 ETH 出金边仅在该笔金额为正时生效。
    b.add_contract_eth_send(
        "royaltyPayoutAddress", amount="royaltyPayout", guard=(Flag("royaltyPayout > 0"),),
        source_ref="MainContractFlattened.sol:1930",
    )
    b.add_contract_eth_send(
        "_makerWallet", amount="makerPayout", guard=(Flag("makerPayout > 0"),),
        source_ref="MainContractFlattened.sol:1933",
    )
    b.add_contract_eth_send(
        "seller", amount="remainingPayout", guard=(Flag("remainingPayout > 0"),),
        satisfies_price="price", source_ref="MainContractFlattened.sol:1934",
    )
    return b
