"""Selected production writes and neutral source spans. Scores are kept separately."""
GYM = ("deployment-773e4885d4024c5c", "contracts/GymSinglePool.sol", "GymSinglePool")
REWARD = ("deployment-cc67fa8645d21fcd", "contracts/Reward.sol", "Reward")
VAULT = ("formal-c4-vader-2021-04-production-v2", "vader-protocol/contracts/Vault.sol", "Vault")
POOLS = (VAULT[0], "vader-protocol/contracts/Pools.sol", "Pools")
CURVES = ("formal-c4-curves", "contracts/Curves.sol", "Curves")

# Each item is a source location exposed through the named entry, then optional
# declarations, local bindings, or downstream reads selected before querying.
PANEL = [
    (GYM, "depositFromOtherContract", (406,406), [41,93,390,467,476,483]),
    (GYM, "depositFromOtherContract", (429,429), [96,416,418,467,471,483]),
    (REWARD, "setReward", (134,136), [106,168,169,173,208,209,211]),
    (REWARD, "releaseCoin", (209,209), [108,208,211]),
    (GYM, "deposit", (342,342), [41,93,321,467,476,483]),
    (GYM, "deposit", (366,366), [96,352,354,467,471,483]),
    (GYM, "deposit", (367,367), [44,93,96,321,467]),
    (REWARD, "generateReward", (179,179), [110,173,208,238,239]),
    (REWARD, "generateReward", (186,194), [109,173,208,230,233,235]),
    (VAULT, "deposit", (87,87), [30,124,157]),
    (VAULT, "deposit", (88,88), [29,158,159]),
    (POOLS, "unlockUnits", (186,186), [27,85,89,185]),
    (CURVES, "transferCurvesToken", (322,322), [96,298,314,321]),
]
