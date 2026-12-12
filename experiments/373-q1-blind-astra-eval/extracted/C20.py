from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C20", caller="U", contracts=("S", "BondVault"), users=("member",))
    # 一次有正额领取的循环迭代，asset = listedAssets[i]。
    b.require_flag("i < listedAssets.length")  # Dao.sol:633
    b.require_flag("claimA > 0")  # Dao.sol:635
    b.require_flag("S == BondVault._DAO().DAO() || S == BondVault.DEPLOYER()")  # Dao.sol:181
    b.require_flag("mapBondAsset_memberDetails[asset].bondedLP[member] > 0")  # Dao.sol:241
    b.require_flag("mapBondAsset_memberDetails[asset].isMember[member]")  # Dao.sol:242
    b.add_custody_deduct("member", asset="ERC20(_pool)", amount="_claimable", source_ref="Dao.sol:246")
    b.add_contract_transfer("member", src="BondVault", asset="ERC20(_pool)", amount="_claimable",
                            source_ref="Dao.sol:251")
    return b
