"""Verify the archived run, its exact inputs and the scoped payment controls."""
from pathlib import Path
import json
from regression import HERE, ROOT, read, sha, run

def row(rows,index):
    (result,) = [q for q in rows if q["effect"]==index]
    return result["checks"]

def check(results):
    panel=results["panel"]
    for host,indices,branches in (
        ("EUSDMiningIncentives", [26], [("EUSD","unsat"),("burn","sat")]),
        ("Router",[12],[("base_transferFrom","unsat"),("base_balance_delta","unsat"),("base_transferTo","sat")]),
        ("Router",[13],[("token_transferFrom","unsat"),("token_balance_delta","unsat"),("token_transferTo","sat")])):
        for branch,verdict in branches:
            for i in indices:
                assert row(panel[host]["branches"][branch]["before"],i)==["sat","sat"]
                assert row(panel[host]["branches"][branch]["after"],i)==["sat",verdict]
    stake=panel["MintableAutoCompundRelockBonus"]
    for mode,verdict in (("bound","sat"),("principal_on_success","unsat"),("principal_without_fees","unsat"),("fee_only_both_active","sat")):
        assert row(stake[mode],8)==["sat",verdict]
    for pay in (4,10):
        assert row(panel["FlanBackstop"]["substitute_payee"][str(pay)],16)==["sat","sat"]
    for idx in (2,5):
        assert row(panel["Vader"]["substitute_payee"]["0"],idx)==["sat","sat"]
    assert all(rec["frozen"]==rec["self"]==rec["bound"] and rec["bound"] for rec in results["positive"].values())
    assert results["short_panel"]["write"]["gt"]==[13,31]
    main=[p for h,p in panel.items() if h!="MintableAutoCompundRelockBonus"]
    for mode,counts in (("baseline",(12,11,4)),("bound",(9,9,3)),("checked",(10,10,3))):
        risks=[q for p in main for q in p[mode] if q["risk"]]
        sites={(i,*q["location"][:2]) for i,p in enumerate(main) for q in p[mode] if q["risk"]}
        assert (len(risks),len(sites),sum(any(q["risk"] for q in p[mode]) for p in main))==counts

if __name__=="__main__":
    for rel,digest in read(HERE/"manifest.json")["files"].items():
        assert sha((ROOT/rel).read_bytes())==digest,rel
    reproduced=run()
    assert json.loads(json.dumps(reproduced))==read(HERE/"results.json")
    check(reproduced)
    print("Verified the four scoped entries, fee control, paired branch answers and retained positive evidence.")
