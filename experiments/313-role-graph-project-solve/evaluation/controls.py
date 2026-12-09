"""Score the seven pre-existing legal operations after the all-project run."""
from pathlib import Path
import sys

D = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D))
from corpus import read, save, sha
from run import CACHE
from semantics import Projection, both, path
from solve import Program

JOBS = read(D / "evaluation/cohort-scenarios.json")
# Guards use the source text and truth value of the pre-existing control branch.
# No guard or family selection here is passed to the original full-project run.
SPECS = [
    ("connext.native","8","TransactionManager","addLiquidity",{"E2","E3"},[("LibAsset.isEther(assetId)",True)],None),
    ("tsuru.721","11","TSURUWrapper","onERC721Received",{"E3"},[],None),
    ("shadow.transfer","16","ShadowFi","transfer",{"E1"},[],None),
    ("shadow.second.burn",None,"ShadowFi","burn",{"E1"},[],None),
    ("novo.transfer","28","NOVO","transfer",{"E1"},[("(getLockedAmount(msg.sender) > 0)",False),("(recipient == uniswapV2Router)",False)],None),
    ("safemoon.transferFrom","41","Safemoon","transferFrom",{"E1"},[],None),
    ("lev.exchange","46","LevErc20","mint",{"C2"},[],"CurveSwap.changeUSDC2USDT"),
]


def evaluate():
    ret, frozen = {}, read(D / "inputs.json.gz")
    for name,root,host,method,families,branches,frame in SPECS:
        files = [p for job in JOBS[root] for p in (D/"runs"/job).glob("*-solve.json.gz")] if root else [
            D / "controls/component-2fbf89c7.json.gz"]
        records = []
        for p in files:
            for gi,g in enumerate(read(p)["groups"]):
                for e in g["entries"]:
                    if e["host"] != host or e["signature"].split("(")[0] != method:
                        continue
                    selected = [q for q in e["claims"] if q["family"] in families and (not frame or frame in q["frames"])]
                    row = {"receipt":str(p.relative_to(D)), "bytecode":e["codegen"],
                           "any_entry_risk":any(q["verdict"]=="risk" for q in e["claims"]), "checks":[]}
                    records.append(row)
                    if not branches:
                        row["checks"] = [[q["id"],q["checks"],q["verdict"]] for q in selected]
                        continue
                    model = read(p.with_name(p.name.replace("-solve","-graph")))["groups"][gi]["state"]
                    ir = read(CACHE/"ir"/(e["ir"]+".json.gz"))
                    projection = Projection(ir,e,model)
                    ids = []
                    for src,holds in branches:
                        choices = [i for i,c in enumerate(ir["conds"]) if c and c["f"]==1 and c.get("v") and
                                   c["k"]=="branch" and c["yes"]==holds and ir["values"][c["v"]]["s"]==src]
                        assert len(choices)==1, (name,src,choices)
                        ids.extend(choices)
                    number = int(p.name.split("-")[0])
                    version = next(x["compiler"]["version"] for x in frozen[p.parent.name]["profiles"] if x["number"]==number)
                    generated = {(q["effect_index"],q["family"],q["kind"]):q for q in projection.queries(version)}
                    program = Program(projection)
                    for q in selected:
                        base = generated[q["effect_index"],q["family"],q["kind"]]
                        program.question(dict(base,assume=both(base["assume"],path(ids))))
                    smt, answers, _ = program.run()
                    row.update(smt2=smt.decode(),smt_sha256=sha(smt),branch=branches)
                    row["check_indices"] = [i for i,a,b in answers]
                    for q, (_,a,b) in zip(selected,answers,strict=True):
                        row["checks"].append([q["id"],[a,b],"risk" if b=="sat" else
                            "infeasible" if a=="unsat" else "no_risk" if (a,b)==("sat","unsat") else "unknown"])
        checks = [c for r in records for c in r["checks"]]
        assert checks, name
        states = {c[2] for c in checks}
        ret[name] = {"result":"risk" if "risk" in states else "no_risk" if "no_risk" in states and
                     "unknown" not in states else "unmeasured","records":records}
    return ret


if __name__ == "__main__":
    report = evaluate()
    save(D/"controls/legal-operations.json.gz",report)
    print({k:v["result"] for k,v in report.items()})
