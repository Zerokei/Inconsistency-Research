from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C33", caller="U", contracts=("S",), users=("from", "owner"))
    b.require_neq("from", "address(0)")  # ERC721BaseToken.sol:380
    b.require_neq("U", "from")  # ERC721BaseToken.sol:383
    b.require_flag("_metaTransactionContracts[U]", False)  # ERC721BaseToken.sol:384
    b.require_flag("operatorEnabled && _operators[id] == U", False)  # ERC721BaseToken.sol:385
    b.require_flag("_superOperators[U]", False)  # ERC721BaseToken.sol:386
    b.add_nft_approval(
        "from", "U", collection="S", is_for_all=True, enforced=True,
        source_ref="ERC721BaseToken.sol:387",
    )
    b.require_eq("from", "owner")  # ERC721BaseToken.sol:364
    b.add_burn("from", asset="NFT(S, id)", amount="1", source_ref="ERC721BaseToken.sol:365")
    return b
