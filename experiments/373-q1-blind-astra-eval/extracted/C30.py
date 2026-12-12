from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C30", caller="U", contracts=("S", "assetId"), users=("router",))
    b.require_neq("router", "address(0)")  # TransactionManager.sol:613
    b.require_flag("amount > 0")  # TransactionManager.sol:616
    b.require_flag("isRenounced || approvedRouters[router]")  # TransactionManager.sol:622
    b.require_flag("isRenounced || approvedAssets[assetId]")  # TransactionManager.sol:625
    b.add_balance_credit(
        "router", asset="ERC20(assetId)", amount="amount", source_ref="TransactionManager.sol:628"
    )
    b.require_neq("assetId", "address(0)")  # TransactionManager.sol:631, LibAsset.sol:17,22
    b.require_eq("msg.value", "0")  # TransactionManager.sol:634
    b.add_transfer_from(
        "U", "S", asset="ERC20(assetId)", amount="amount", source_ref="LibAsset.sol:69"
    )
    return b
