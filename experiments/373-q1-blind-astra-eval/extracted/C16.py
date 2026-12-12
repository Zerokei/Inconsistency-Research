from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    # lender 是 _loan.tranche[_minTranche].lender（MultiSourceLoan.sol:1112）。
    b = Q1GraphBuilder("C16", caller="U", contracts=("S",), users=("lender",))
    b.require_eq("_loan.hash()", "_loans[_loanId]")  # MultiSourceLoan.sol:646
    b.require_flag("_loan.startTime + _loan.duration >= block.timestamp")  # MultiSourceLoan.sol:649
    b.require_flag("_minTranche + 1 < _maxTranche")  # MultiSourceLoan.sol:1095
    b.require_flag("_maxTranche <= _loan.tranche.length")  # MultiSourceLoan.sol:1119-1120
    # 以下两个条件对 [_minTranche, _maxTranche) 内的每个分层都成立。
    b.require_flag("all merged tranches have lender == lender of first merged tranche")  # MultiSourceLoan.sol:1121
    b.require_flag("all merged tranches have startTime == startTime of first merged tranche")  # MultiSourceLoan.sol:1121
    b.require_flag("principalAmount > 0")  # MultiSourceLoan.sol:1139
    return b
