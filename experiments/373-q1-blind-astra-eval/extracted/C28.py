from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C28", caller="U",
        contracts=("S", "contractAddress", "paymentERC20", "cancellationRegistry",
                   "paymentERC20Registry", "royaltyRegistry"),
        users=("buyer", "seller", "royaltyPayoutAddress", "_makerWallet"),
    )
    payment = "ERC20(paymentERC20)"
    # 选取无附带 ETH、三笔 ERC-20 分账均为正额的成交路径。
    b.require_flag("msg.value == 0")  # 1716，payable 入口的路径取值
    b.require_flag("paused()", expected=False)  # 1254
    b.require_flag("_status != _ENTERED")  # 1348
    b.require_flag("getSellOrderCancellationBlockNumber(seller, contractAddress, tokenId) < createdAtBlockNumber")  # 1719
    # currentPrice 是签名中的时间、价格参数在成交时按 1806–1814 行计算的总价。
    b.add_signature(
        "seller", enforced=True, min_valid_signers=1, non_zero_signer=True,
        signed_assets=["NFT(contractAddress, tokenId)"], signed_price_asset=payment,
        signed_price_amount="currentPrice", signed_payee="seller",
        source_ref="MainContractFlattened.sol:2121",
    )
    b.require_flag("block.timestamp > startTime")  # 1727
    b.require_flag("block.timestamp < endTime")  # 1730
    b.require_flag("paymentERC20 != address(0)")  # 1740
    b.require_flag("paymentERC20Registry.isApprovedERC20(paymentERC20)")  # 1964
    b.require_flag("IERC20(paymentERC20).balanceOf(buyer) >= currentPrice")  # 1968
    b.add_allowance_spend(
        "buyer", "S", asset=payment, amount="currentPrice", enforced=True,
        consumed=False, source_ref="MainContractFlattened.sol:1974",
    )
    b.require_flag("contractAddress.supportsInterface(InterfaceId_ERC721)")  # 2125
    b.add_nft_approval(
        "seller", "S", collection="contractAddress", is_for_all=True,
        enforced=True, source_ref="MainContractFlattened.sol:2129",
    )
    b.add_nft_transfer_from(
        "seller", "buyer", collection="contractAddress", token_id="tokenId",
        source_ref="MainContractFlattened.sol:2134",
    )
    b.require_flag("currentPrice > 0")  # 2083
    b.require_flag("royaltyPayout > 0")  # 1948
    b.require_flag("makerPayout > 0")  # 1945，本路径的正额条件
    b.require_flag("remainingPayout > 0")  # 1946，本路径的正额条件
    b.add_transfer_from(
        "buyer", "royaltyPayoutAddress", asset=payment, amount="royaltyPayout",
        source_ref="MainContractFlattened.sol:1949",
    )
    b.add_transfer_from(
        "buyer", "_makerWallet", asset=payment, amount="makerPayout",
        source_ref="MainContractFlattened.sol:1956",
    )
    b.add_transfer_from(
        "buyer", "seller", asset=payment, amount="remainingPayout",
        satisfies_price="currentPrice", source_ref="MainContractFlattened.sol:1957",
    )
    return b
