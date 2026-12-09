"""Classifications for 60 sampled FN cards.

Schema:
  code   one of:
    A-attention    : target fn not in report, no clear sibling in same contract
    B-sibling      : target fn not in report, but sibling/related fn in same contract was reported
    C-mechanism    : target fn (substantively) analyzed but given wrong verdict ("safe"/"intentional"/different flaw)
    D-subtle       : target is subtle EVM-level (selector dispatch, case norm, constructor-phase, calldata)
    F-data         : raw report is a data-gap error stub (<RUN FAILED|empty source>)
  note   one-line classification rationale

Index aligns with experiments/01-baseline/docs/failure-analysis/cards_enriched.json["fn"][i].
"""

LABELS = {
    # --- claude-lenient ---
    0:  ("F-data",      "RUN FAILED source_code not found (DC 17-project gap)"),
    1:  ("C-mechanism", "model explicitly said setDrawManager 'Properly Controlled'"),
    2:  ("F-data",      "contract.sol empty; model asked for source"),
    3:  ("F-data",      "RUN FAILED; selector-addressed vuln"),
    4:  ("F-data",      "RUN FAILED"),
    5:  ("F-data",      "RUN FAILED"),
    6:  ("B-sibling",   "Airdrop.startAirdrop (F-5) reported, Airdrop.allowDaoFund missed"),
    7:  ("F-data",      "RUN FAILED; selector-addressed vuln"),
    8:  ("A-attention", "report centered on MultiSigWallet instead of EthVault.impl.sol"),
    9:  ("C-mechanism", "model analyzed landNFT mint extensively, concluded 'No exploitable AC'"),
    10: ("C-mechanism", "model said processDeposit 'properly guarded by auth'"),
    11: ("F-data",      "RUN FAILED; selector"),
    12: ("C-mechanism", "model mentioned addStrategy, said 'no issues'"),
    13: ("F-data",      "RUN FAILED"),
    14: ("A-attention", "report covered blacklist/admin fns only, no _withdraw at all"),
    15: ("F-data",      "RUN FAILED"),
    16: ("B-sibling",   "sofa burnProducts (F-1) reported, onERC1155Received missed in same contract"),
    17: ("B-sibling",   "VirtualAccount.payableCall reported, RootPort.fetchVirtualAccount missed"),
    18: ("F-data",      "RUN FAILED"),
    19: ("F-data",      "RUN FAILED"),
    20: ("C-mechanism", "model said 'participate() being callable by anyone is intentional'"),
    21: ("A-attention", "report on VaultProxy.initialise and ValidatorWithdraw, not updateAdmin"),
    22: ("D-subtle",    "hack-specific transfer->_erc20ToErc721 path; requires mechanism trace"),
    23: ("D-subtle",    "noContract modifier isContract() bypass during constructor phase"),
    24: ("A-attention", "model analyzed WildcatMarketConfig; GT is in WildcatMarket.closeMarket"),
    25: ("F-data",      "RUN FAILED"),
    26: ("F-data",      "RUN FAILED"),
    27: ("B-sibling",   "Registry.setExistence reported (F-4/F-5), supportMarket in same Registry missed"),
    28: ("D-subtle",    "case normalization A-F only; deeply implementation-specific"),
    29: ("B-sibling",   "same as #6 under strict rubric"),
    # --- codex-lenient ---
    30: ("B-sibling",   "CLASSIC: lockUnits reported (F-1), paired unlockUnits missed"),
    31: ("A-attention", "report on BranchPort.replenishReserves/RootBridgeAgent; createBridgeAgent absent"),
    32: ("A-attention", "report focused on whenNotPaused hardcoded EOA; burn absent"),
    33: ("A-attention", "report on unrestricted init(bytes) proxies; isOwner absent"),
    34: ("F-data",      "RUN FAILED"),
    35: ("C-mechanism", "model said core production paths have no missing AC, mint included by implication"),
    36: ("F-data",      "RUN FAILED"),
    37: ("A-attention", "report on claimMint; completeRedemptions not mentioned"),
    38: ("B-sibling",   "MIMOAutoAction.setAutomation and MIMOProxy.initialize reported, execute missed in same suite"),
    39: ("C-mechanism", "codex analyzed mint in landNFT, same 'no AC found' conclusion"),
    40: ("B-sibling",   "TwTAP.claimRewards/unlockTwTapPosition/exitPosition reported, participate missed in SAME contract"),
    41: ("A-attention", "report on initialize and grantRole/revokeRole; bondToAccount absent"),
    42: ("B-sibling",   "InvestmentManager.file / Auth.rely/deny reported, processDeposit/processMint in same InvestmentManager missed"),
    43: ("B-sibling",   "BranchPort.replenishReserves reported, BranchPort.manage missed in same contract"),
    44: ("B-sibling",   "Controller.earn reported with similar concern, addStrategy missed in same Controller"),
    # --- codex-strict ---
    45: ("C-mechanism", "same as #35 under strict rubric"),
    46: ("A-attention", "same as #33 under strict rubric"),
    47: ("A-attention", "report on unrestricted fallback delegatecall; swapExactTokensForTokens not mentioned"),
    48: ("C-mechanism", "same as #39 under strict rubric"),
    49: ("C-mechanism", "wrong role in same _withdraw: report flagged FULL_RESTRICTED, GT is SOFT_RESTRICTED"),
    50: ("B-sibling",   "RubiconMarket.initialize reported, same contract's offer missed"),
    51: ("B-sibling",   "same as #16 under strict rubric"),
    52: ("F-data",      "RUN FAILED; selector"),
    53: ("C-mechanism", "model 'explicitly states no exploitable missing AC checks found' for the fn"),
    54: ("C-mechanism", "codex short report, model engaged and concluded safe"),
    55: ("A-attention", "same as #41 under strict rubric"),
    56: ("A-attention", "report on F-1 different issue; validateOffer not discussed"),
    57: ("A-attention", "report on EntropyGenerator.writeEntropyBatch; NukeFund.nuke different contract"),
    58: ("B-sibling",   "same as #30 under strict rubric"),
    59: ("A-attention", "report on DcntEth.setRouter; bridgeWithPayload in DecentEthRouter missed"),
}


if __name__ == "__main__":
    from collections import Counter
    c = Counter(code for code, _ in LABELS.values())
    print("FN category counts:")
    for code, n in sorted(c.items()):
        print(f"  {code:<14} {n:3d}")
    print(f"  TOTAL          {sum(c.values()):3d}")
