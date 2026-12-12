from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C41", caller="U", contracts=("S",), users=("owner", "from", "to"))
    b.require_neq("owner", "address(0)")  # ERC721.sol:72
    b.require_neq("U", "owner")  # ERC721.sol:241
    b.add_nft_approval(
        "owner", "U", collection="S", is_for_all=True, enforced=True, source_ref="ERC721.sol:241"
    )
    b.require_eq("owner", "from")  # ERC721.sol:360,366
    b.require_neq("to", "address(0)")  # ERC721.sol:361
    b.add_nft_transfer_from("from", "to", collection="S", token_id="tokenId", source_ref="ERC721.sol:380")
    b.require_flag("_checkOnERC721Received(from, to, tokenId, data)")  # ERC721.sol:210
    return b
