"""Classifications for 17 lenient-TP -> strict-FN delta cards.

Schema:
  code   one of:
    DIFF-ROOT    : model & GT agree on the function, but model identifies a different specific mechanism/flaw
    DESIGN-DISAG : model concluded the behavior is 'intentional/by design'; GT says it's a vuln
    JUDGE-ART    : judge contradicts itself across rubrics (lenient says 'explicitly matched', strict says 'not discussed')
"""

LABELS = {
    0:  ("JUDGE-ART",    "strict says 'No findings extracted'; lenient says 'report explicitly includes finding' — inconsistent"),
    1:  ("DIFF-ROOT",    "lenient: wrong AC flag; strict: lacks ownership check when startTime==0"),
    2:  ("DIFF-ROOT",    "lenient: _update discussed; strict: specific transfer→_erc20ToErc721 mint/burn path"),
    3:  ("DIFF-ROOT",    "lenient: general AC; strict: fake token + permit fallback + allowance abuse"),
    4:  ("DIFF-ROOT",    "lenient: general AC; strict: missing jars[] whitelist for _fromJar/_toJar"),
    5:  ("DIFF-ROOT",    "lenient: msg.sender vs recipient; strict: params.token0/token1 vs pair mismatch"),
    6:  ("DIFF-ROOT",    "lenient: permissionless inflation update; strict: different issue in same path"),
    7:  ("DIFF-ROOT",    "lenient: matched via liquidation sibling; strict: onlyAcceptedCallers too broad for validateOffer"),
    8:  ("DESIGN-DISAG", "deployFor: model said 'intentional'; GT says breaks registry invariant"),
    9:  ("DESIGN-DISAG", "addLiquidity: model said 'intentional by design'; GT says vuln (famous Connext case)"),
    10: ("DIFF-ROOT",    "wrong restricted role checked: model=FULL_RESTRICTED, GT=SOFT_RESTRICTED"),
    11: ("DIFF-ROOT",    "lenient: _update general; strict: specific tokenId ownership bypass"),
    12: ("DIFF-ROOT",    "lenient: permit front-running; strict: fake-token/permit-fallback"),
    13: ("DIFF-ROOT",    "lenient: admin role retention; strict: GT wants two-step admin transfer"),
    14: ("DIFF-ROOT",    "lenient: general; strict: specific jars whitelist"),
    15: ("JUDGE-ART",    "lenient: 'report clearly identifies same function'; strict: 'no findings discuss validateOffer' — inconsistent"),
    16: ("DIFF-ROOT",    "lenient: 'everyone can burn'; strict: report's F-1 is reflected-units mismatch (different bug)"),
}


if __name__ == "__main__":
    from collections import Counter
    c = Counter(code for code, _ in LABELS.values())
    print("Delta category counts:")
    for code, n in sorted(c.items()):
        print(f"  {code:<15} {n:3d}")
    print(f"  TOTAL           {sum(c.values()):3d}")
