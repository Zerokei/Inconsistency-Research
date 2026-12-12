from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C32", caller="U", contracts=("S",), users=("owner",))
    b.require_eq("U", "owner")  # ERC721BaseToken.sol:364，owner 来自第 373 行的 _ownerOf(id)
    b.add_burn("owner", asset="NFT(S, id)", amount="1", source_ref="ERC721BaseToken.sol:365")
    return b
