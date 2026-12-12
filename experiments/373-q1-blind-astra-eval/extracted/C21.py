from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder(
        "C21", caller="U", users=("member",),
        contracts=("S", "pool", "_POOLFACTORY", "_DAOVAULT", "_BONDVAULT", "_RESERVE", "BASE", "_UTILS"),
    )
    b.require_flag("_POOLFACTORY.isCuratedPool(pool)")  # Dao.sol:510
    b.require_flag("amount > 0")  # Dao.sol:511
    b.require_flag("isMember[member]")  # Dao.sol:512
    b.require_flag("_DAOVAULT.getMemberWeight(member) + _BONDVAULT.getMemberWeight(member) > 0")  # Dao.sol:516
    b.require_flag("_RESERVE.emissions()")  # Dao.sol:535
    # harvest 调用 grantFunds(reward, U)，此处仅有外部接口（Dao.sol:331、543）。
    b.add_transfer_from("U", "_DAOVAULT", asset="ERC20(pool)", amount="amount", source_ref="Dao.sol:519")
    # depositLP 属于外部调用（Dao.sol:520），成员的 LP 账本在 DaoVault 内更新。
    return b
