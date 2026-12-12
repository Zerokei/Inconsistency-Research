from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C04", caller="U", contracts=("S", "assetId"), users=("router",))
    asset = "ERC20(assetId)"

    b.require_flag("_status != _ENTERED")  # TransactionManager.sol:1250
    b.require_flag("amount > 0")  # TransactionManager.sol:1524
    b.require_neq("assetId", "address(0)")  # TransactionManager.sol:1527,1144,1147
    b.require_flag("msg.value == 0")  # TransactionManager.sol:1530
    b.require_flag("assetId.code.length > 0")  # TransactionManager.sol:1072,829
    b.require_flag("success")  # TransactionManager.sol:1073,1074,1046
    b.require_flag("returnData.length == 0 || abi.decode(returnData, (bool))")  # TransactionManager.sol:1075,1531

    b.add_transfer_from("router", "S", asset=asset, amount="amount", source_ref="TransactionManager.sol:1531")
    b.add_balance_credit("router", src="S", asset=asset, amount="amount", source_ref="TransactionManager.sol:1535")
    return b
