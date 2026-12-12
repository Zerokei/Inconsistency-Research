from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    borrower = "tokenData.owner"
    winner = "vars.winningBidder"
    debt_asset = "ERC20(params.asset)"
    collection = "params.nftAsset"
    token_id = "params.nftTokenIds[0]"
    b = Q1GraphBuilder("C29", caller="U", contracts=("S",),
                       users=(borrower, "loanData.lastBidder", winner))

    # 库实现未随输入提供，校验调用仅记录成功返回。
    b.require_flag("validateIsolateLiquidateBasic succeeded")  # IsolateLogic.sol:410
    b.require_flag("params.nftTokenIds.length == 1")  # IsolateLogic.sol:415
    b.require_flag("validateIsolateLiquidateLoan succeeded")  # IsolateLogic.sol:423
    b.require_eq("loanData.lastBidder", winner)  # IsolateLogic.sol:429
    b.require_flag("block.timestamp > vars.auctionEndTimestamp")  # IsolateLogic.sol:432
    # 选取出价高于欠款的子路径，余额返给借款人。
    b.require_flag("loanData.bidAmount > vars.borrowAmount")  # IsolateLogic.sol:443
    b.add_balance_deduct(borrower, asset="scaledIsolateBorrow(params.asset, loanData.reserveGroup)",
                         amount="loanData.scaledAmount", source_ref="IsolateLogic.sol:448")
    b.add_contract_transfer(borrower, asset=debt_asset, amount="vars.remainBidAmounts[0]",
                            source_ref="IsolateLogic.sol:452")
    b.require_flag("vars.totalBidAmount + vars.totalExtraAmount >= vars.totalBorrowAmount")  # IsolateLogic.sol:465
    b.require_flag("vars.totalBorrowAmount + vars.totalRemainAmount <= vars.totalBidAmount")  # IsolateLogic.sol:470
    # 托管出价转入流动性，两笔池内账目均由 S 持有。
    b.add_transfer_from("S", "S", asset=debt_asset, amount="vars.totalBorrowAmount",
                        source_ref="IsolateLogic.sol:483")
    b.require_flag("params.supplyAsCollateral", expected=False)  # IsolateLogic.sol:486
    b.add_custody_deduct(borrower, asset=f"NFT({collection}, {token_id})", amount="1",
                         source_ref="IsolateLogic.sol:489")
    b.add_nft_transfer_from("S", winner, collection=collection, token_id=token_id,
                            source_ref="IsolateLogic.sol:491")
    return b
