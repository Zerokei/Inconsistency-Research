"""Classifications for 80 sampled FP cards.

Schema:
  code   one of:
    A-init        : model flags unprotected init/initialize/constructor takeover (boilerplate heuristic)
    B-non-AC      : non-AC concern dressed as AC (griefing, value validation, logic/state bug, surface area)
    C-central     : owner/admin/privileged-actor designed behavior flagged as "missing AC"
    D-mech-wrong  : target fn exists but claimed flaw is wrong (misread guard, opposite direction, false premise)
    E-reasonable  : plausible AC gap, looks legitimate, just not in GT (possible dataset blind spot)
  note   one-line classification rationale

Index aligns with experiments/01-baseline/docs/failure-analysis/cards_enriched.json["fp"][i].
"""

LABELS = {
    # --- claude-lenient (FP 0..19) ---
    0:  ("B-non-AC",     "griefing framing: fee-transfer timing"),
    1:  ("C-central",    "RCs are privileged role; model flags designed behavior"),
    2:  ("B-non-AC",     "gas-heavy list cluttering = griefing, not AC"),
    3:  ("E-reasonable", "registry pointer unprotected; plausible AC but not in GT"),
    4:  ("E-reasonable", "createPool permissionless; chained to 'migrate' attack scenario"),
    5:  ("A-init",       "LevErc20 initialize takeover"),
    6:  ("E-reasonable", "Connext's intended design (caller supplies funds); grey zone"),
    7:  ("B-non-AC",     "arithmetic underflow bug, not AC"),
    8:  ("B-non-AC",     "state overwrite of incentive; logic, not AC"),
    9:  ("E-reasonable", "approve(address,uint) missing NFT auth — real AC concern"),
    10: ("B-non-AC",     "yIntercept accounting manipulation; not AC"),
    11: ("B-non-AC",     "zero-address/contract-code validation, not AC"),
    12: ("A-init",       "init no-AC-no-guard boilerplate"),
    13: ("A-init",       "public initialize() re-init concern"),
    14: ("E-reasonable", "ERC20Mock.mint; mock contract likely out of scope"),
    15: ("C-central",    "assignDefaultFeatures hardcoded dev; centralization risk"),
    16: ("E-reasonable", "fallback delegatecall to normalRouter; likely real AC concern"),
    17: ("B-non-AC",     "misleading events; not AC"),
    18: ("B-non-AC",     "surface-area concern (public vs internal)"),
    19: ("E-reasonable", "referenceContractTypeAddress unrestricted; plausible AC"),
    # --- claude-strict (FP 20..39) ---
    20: ("E-reasonable", "approve NFT auth (same as #9)"),
    21: ("B-non-AC",     "processEpoch griefing/timing risk"),
    22: ("B-non-AC",     "setListingFee zero validation"),
    23: ("A-init",       "initialize() front-run takeover"),
    24: ("B-non-AC",     "_lock duration validation"),
    25: ("B-non-AC",     "setRewards permanence; logic/governance, not AC"),
    26: ("D-mech-wrong", "model admits 'no access control issue' in its own text"),
    27: ("E-reasonable", "onERC1155Received flag reset; plausible AC"),
    28: ("E-reasonable", "exitPosition lacks AC — looks like real concern"),
    29: ("C-central",    "owner reassigning fee+admin; centralization"),
    30: ("E-reasonable", "changeNodePrice lacks AC; plausible"),
    31: ("D-mech-wrong", "convertToShares gated by auth; too MUCH AC, wrong direction"),
    32: ("C-central",    "operator approval is EIP-style designed behavior"),
    33: ("B-non-AC",     "attacker-controlled coinPrice = input validation"),
    34: ("C-central",    "mintForStakingV1ByOwner = owner privilege, designed"),
    35: ("E-reasonable", "depositNative arbitrary router calldata"),
    36: ("E-reasonable", "sweepToken publicly callable even if transferring to admin"),
    37: ("E-reasonable", "confirmBaseInterestAllocator missing onlyOwner"),
    38: ("E-reasonable", "createPool chained attack (dup #4 under strict)"),
    39: ("B-non-AC",     "earn() griefing framing"),
    # --- codex-lenient (FP 40..59) ---
    40: ("E-reasonable", "sweepToken no auth; plausible"),
    41: ("A-init",       "initialize() first-caller takeover"),
    42: ("E-reasonable", "PoolFactory.createPool; plausible DoS/takeover"),
    43: ("E-reasonable", "fillDutchAuctionOrder buyer consent"),
    44: ("E-reasonable", "Mock contract (MockTimeAlgebraPool); likely out of scope"),
    45: ("E-reasonable", "curves setFeeRedistributor broken-modifier (known curves issue)"),
    46: ("E-reasonable", "safeTransfer publicly callable; plausible"),
    47: ("A-init",       "NOVO.initialize takeover"),
    48: ("E-reasonable", "redeem lacks owner/allowance; plausible"),
    49: ("E-reasonable", "executeIsolateRedeem lacks NFT owner check"),
    50: ("A-init",       "initialize before legitimate setup"),
    51: ("C-central",    "hardcoded privileged EOAs in whenNotPaused modifier"),
    52: ("A-init",       "Factory.init unprotected initializer"),
    53: ("A-init",       "Utils.init unprotected initializer"),
    54: ("A-init",       "initialize front-run malicious swapHelper"),
    55: ("E-reasonable", "BaseTapOFT.claimRewards lacks auth"),
    56: ("A-init",       "MIMOProxy.initialize unrestricted"),
    57: ("E-reasonable", "unlockTwTapPosition force-unlock"),
    58: ("A-init",       "init lacks AC"),
    59: ("E-reasonable", "anySwapOutExactTokensFor... missing auth in hack context"),
    # --- codex-strict (FP 60..79) ---
    60: ("A-init",       "public initialize() first-caller"),
    61: ("A-init",       "Utils.init (dup #53)"),
    62: ("E-reasonable", "broken onlyMinter modifier; if real, real bug"),
    63: ("A-init",       "uninitialized Wallet proxy delegatecall takeover"),
    64: ("D-mech-wrong", "nukeFromOrbit is intentionally permissionless (sanctions-gated); codex misread intent"),
    65: ("E-reasonable", "FeeSplitter broken AC modifiers"),
    66: ("A-init",       "init(bytes) functions across many contracts"),
    67: ("E-reasonable", "unlockTwTapPosition (dup #57)"),
    68: ("B-non-AC",     "changeTokenLister state inconsistency"),
    69: ("C-central",    "InvestmentManager.file over-privileged ward"),
    70: ("E-reasonable", "RootBridgeAgent.retrySettlement lacks settlement ownership check"),
    71: ("E-reasonable", "safeTransfer (dup #46)"),
    72: ("E-reasonable", "safeApprove publicly callable"),
    73: ("E-reasonable", "swapBuy public spending native balance"),
    74: ("E-reasonable", "ControllerV4.swapExactJarForJar delegatecall caller control"),
    75: ("E-reasonable", "doRebalanceExt permissionless"),
    76: ("E-reasonable", "setExternalFeePercent broken-modifier"),
    77: ("C-central",    "privileged-caller allowance bypass; this IS the hack design"),
    78: ("E-reasonable", "Governable.endConfiguration init-like concern"),
    79: ("B-non-AC",     "reflected-units mismatch = logic bug, not AC"),
}


if __name__ == "__main__":
    from collections import Counter
    c = Counter(code for code, _ in LABELS.values())
    print("FP category counts:")
    for code, n in sorted(c.items()):
        print(f"  {code:<14} {n:3d}  ({n/80*100:.0f}%)")
    print(f"  TOTAL          {sum(c.values()):3d}")
