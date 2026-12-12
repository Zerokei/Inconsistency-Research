from q1_graph import Q1GraphBuilder


def build_case() -> Q1GraphBuilder:
    b = Q1GraphBuilder("C10", caller="U", contracts=("S", "erc721"), users=("token_owner",))
    b.require_neq("U", "address(0)")  # MainContractFlattened.sol:459, 514
    b.require_neq("to", "address(0)")  # MainContractFlattened.sol:462
    b.require_flag("isValidTokenId(value)")  # MainContractFlattened.sol:900, 929, 956
    b.require_eq("to", "S")  # MainContractFlattened.sol:933
    b.add_burn(
        "token_owner", asset="NFT(erc721, value)", amount="1",
        source_ref="MainContractFlattened.sol:1072",
    )
    # _mint 调用 _update 时，接收方是 U，铸造数量大于 token ID 上限。
    b.require_neq("U", "S")  # MainContractFlattened.sol:517, 933
    b.require_neq("U", "erc721")  # MainContractFlattened.sol:517, 933
    b.add_mint(
        "U", src="S", asset="ERC20(S)",
        amount="(TRANSFORM_PRICE * (10000 - TRANSFORM_LOSE_RATE)) / 10000",
        source_ref="MainContractFlattened.sol:1073",
    )
    return b
