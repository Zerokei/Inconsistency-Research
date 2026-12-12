from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C11", caller="U", contracts=("S",), users=("from", "owner", "ownerOf(id)"))
    b.require_eq("from", "owner")  # MainContractFlattened.sol:525
    b.add_burn("ownerOf(id)", asset="NFT(S, id)", amount="1", source_ref="MainContractFlattened.sol:526")
    b.add_balance_deduct("from", asset="_numNFTPerAddress", amount="1", source_ref="MainContractFlattened.sol:527")
    return b
