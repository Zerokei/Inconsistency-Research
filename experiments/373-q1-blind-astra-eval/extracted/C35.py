from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C35", caller="U", contracts=("S", "_fundsAsset"), users=("_borrower",))
    b.require_flag("amount_ > 0")  # MapleLoan.sol:94
    b.add_transfer_from(
        "U", "S", asset="ERC20(_fundsAsset)", amount="amount_", source_ref="MapleLoan.sol:94"
    )
    b.require_neq("U", "_borrower")  # MapleLoan.sol:97
    b.require_flag("_getUnaccountedAmount(_fundsAsset) >= principal_ + interest_")  # MapleLoan.sol:99
    # 第 102 行调用的 _makePayment 实现位于所给文件之外。
    return b
