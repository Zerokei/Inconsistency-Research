from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C18", caller="U", contracts=("S",), users=("_borrower", "_lender"))
    b.require_flag("amount_ == 0")  # MapleLoan.sol:1503
    b.require_flag("_paymentsRemaining > 0")  # MapleLoan.sol:922-927
    b.require_flag("_getUnaccountedAmount(_fundsAsset) == 0")  # MapleLoan.sol:918
    b.require_flag("totalPaid_ > 0")  # MapleLoan.sol:914，取正额还款路径
    b.require_flag("_drawableFunds >= totalPaid_")  # MapleLoan.sol:918
    b.add_custody_deduct(
        "_borrower", asset="ERC20(_fundsAsset)", amount="totalPaid_", source_ref="MapleLoan.sol:918"
    )
    b.add_balance_credit(
        "_lender", src="S", asset="ERC20(_fundsAsset)", amount="totalPaid_", source_ref="MapleLoan.sol:920"
    )
    return b
