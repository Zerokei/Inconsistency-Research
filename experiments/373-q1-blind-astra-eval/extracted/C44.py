from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C44", caller="U", contracts=("S", "_asset"), users=("owner", "receiver"))
    b.require_flag("assets > 0")  # 指定路径，ERC4626.sol:177
    b.require_flag("assets <= maxWithdraw(owner)")  # ERC4626.sol:178
    b.require_flag("shares > 0")  # 指定路径，shares = previewWithdraw(assets)，ERC4626.sol:180
    b.require_neq("U", "owner")  # ERC4626.sol:237
    b.require_flag("currentAllowance != type(uint256).max")  # ERC20.sol:326
    b.require_flag("owner != address(0)")  # ERC20.sol:309、278
    b.require_flag("U != address(0)")  # ERC20.sol:310
    b.add_allowance_spend(
        "owner", "U", asset="ERC20(S)", amount="shares",
        enforced=True, consumed=True, source_ref="ERC20.sol:329",
    )  # ERC20.sol:327 检查额度，ERC20.sol:312 写回余额度。
    b.require_flag("balanceOf(owner) >= shares")  # ERC20.sol:283
    b.add_burn("owner", asset="ERC20(S)", amount="shares", source_ref="ERC4626.sol:247")
    b.add_contract_transfer(
        "receiver", src="S", asset="ERC20(_asset)", amount="assets", source_ref="ERC4626.sol:248",
    )
    return b
