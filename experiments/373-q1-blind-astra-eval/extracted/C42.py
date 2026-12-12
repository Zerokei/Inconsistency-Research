from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C42", caller="U", contracts=("S",), users=("from", "to"))
    b.require_flag("amount > 0")  # 指定路径对 ERC1155.sol:121 参数的限制
    b.require_neq("from", "U")  # ERC1155.sol:125
    b.add_nft_approval(
        "from", "U", collection="S", is_for_all=True, enforced=True,
        source_ref="ERC1155.sol:125",
    )
    b.require_flag("to != address(0)")  # ERC1155.sol:167
    b.require_flag("fromBalance >= amount")  # ERC1155.sol:176
    b.add_transfer_from(
        "from", "to", asset="NFT(S, id)", amount="amount",
        source_ref="ERC1155.sol:178",  # 配对入账见 ERC1155.sol:180
    )
    b.require_flag("!to.isContract() || onERC1155Received returned its selector")  # ERC1155.sol:475–484
    return b
