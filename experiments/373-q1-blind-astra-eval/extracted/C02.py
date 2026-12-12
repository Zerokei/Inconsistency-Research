from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    # params.msgSender 取自 unpackTrailingParamMsgSender()；给定文件未提供其实现。
    # loanData.lastBidder 是交割前的中标人。入口将解包结果传给交割逻辑。
    recipient = "params.msgSender"  # IsolateLiquidation.sol:83,94
    owner = "tokenData.owner"  # 清除托管记录前的持有人，IsolateLogic.sol:4446-4448
    collection = "params.nftAsset"
    token_id = "params.nftTokenIds[0]"
    b = Q1GraphBuilder("C02", caller="U", contracts=("S", "params.asset", collection),
                       users=(owner, "loanData.lastBidder", recipient))

    b.require_flag("whenNotPaused")  # IsolateLiquidation.sol:82
    b.require_flag("nonReentrant")  # IsolateLiquidation.sol:82
    b.require_flag("params.asset != Constants.NATIVE_TOKEN_ADDRESS")  # IsolateLiquidation.sol:85
    b.require_flag("msg.value == 0")  # IsolateLiquidation.sol:89
    b.require_flag("debtAssetData.lastUpdateTimestamp == block.timestamp")  # IsolateLogic.sol:3580
    b.require_flag("poolData.poolId != 0 && !poolData.isPaused")  # IsolateLogic.sol:5178-5179
    b.require_flag("debtAssetData passes validateAssetBasic")  # IsolateLogic.sol:5183-5193,5741
    b.require_flag("debtAssetData.assetType == Constants.ASSET_TYPE_ERC20")  # IsolateLogic.sol:5742
    b.require_flag("nftAssetData passes validateAssetBasic")  # IsolateLogic.sol:5183-5193,5744
    b.require_flag("nftAssetData.assetType == Constants.ASSET_TYPE_ERC721")  # IsolateLogic.sol:5745
    b.require_flag("params.nftTokenIds.length == 1")  # IsolateLogic.sol:5747,6257
    b.require_flag("debtGroupData.rateModel != address(0)")  # IsolateLogic.sol:5197,5756
    b.require_flag("loanData.loanStatus == Constants.LOAN_STATUS_AUCTION")  # IsolateLogic.sol:5758
    b.require_eq("loanData.reserveAsset", "params.asset")  # IsolateLogic.sol:5759
    b.require_flag("block.timestamp > vars.auctionEndTimestamp")  # IsolateLogic.sol:6268
    b.require_flag("loanData.bidAmount == vars.borrowAmount && vars.borrowAmount > 0")  # IsolateLogic.sol:6271-6280

    # 借款人的扣项以缩放债务单位记账。4235 的总债务同步反映同一笔扣减。
    b.add_balance_deduct(owner, asset="userScaledIsolateBorrow(params.asset)",
                         amount="loanData.scaledAmount", source_ref="IsolateLogic.sol:4236")
    b.require_flag("vars.totalBidAmount + vars.totalExtraAmount >= vars.totalBorrowAmount")  # IsolateLogic.sol:6300
    # 同一合约把已托管的出价转入可用流动性账本（4308-4309）。
    b.add_transfer_from("S", "S", asset="ERC20(params.asset)", amount="vars.totalBorrowAmount",
                        source_ref="IsolateLogic.sol:4308")

    b.require_flag("params.supplyAsCollateral", False)  # IsolateLogic.sol:6316-6321
    b.require_flag("tokenData.supplyMode == Constants.SUPPLY_MODE_ISOLATE")  # IsolateLogic.sol:4444
    b.add_custody_deduct(owner, asset=f"NFT({collection}, {token_id})", amount="1",
                         source_ref="IsolateLogic.sol:4446")
    b.require_neq(recipient, "address(0)")  # IsolateLogic.sol:4535
    b.add_nft_transfer_from("S", recipient, collection=collection, token_id=token_id,
                            source_ref="IsolateLogic.sol:4542")
    b.require_flag("poolSizeBefore == poolSizeAfter + 1")  # IsolateLogic.sol:4547
    return b
