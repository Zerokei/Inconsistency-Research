"""Verify paired source projections, run fixed controls and rescore frozen default scans."""
import argparse
from collections import Counter
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import zipfile

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
sys.path.insert(0, str(ROOT/"Scanner"))
from controls import account_controls, controls
sys.path.insert(0, str(EX/"324-scanner-authorization-graph"))
from score import score, encode
from scanner.authorization.rule import classify
from scanner.authorization.extract import Extractor
from scanner.authorization.graph import Graph

PRIOR = EX/"327-redeemable-account-use"
BASE = EX/"324-scanner-authorization-graph"


def read(p):
    return json.loads(p.read_bytes())


def unpack(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def compare_call_paths():
    previous = importlib.util.spec_from_file_location("scanner.authorization.prior329", HERE/"original/extract.py")
    original = importlib.util.module_from_spec(previous)
    previous.loader.exec_module(original)
    baseline = read(EX/"328-instance-evidence-ablation/results.json")
    project = baseline["measurements"]["vader-h14/AC-LP-COLLATERAL-CONSENT-01"]
    groups = unpack(EX/"313-role-graph-project-solve/runs"/project["job"]/"01-graph.json.gz")["groups"]
    by_ir = {e["ir"]:(e,group["state"]) for group in groups for e in group["entries"] if e.get("ir")}
    output = {}
    with zipfile.ZipFile(EX/"315-role-graph-regression/ir.zip") as archive:
        for link in project["links"]:
            if link["site"][:2] != ["vader-protocol/contracts/Router.sol",390]:
                continue
            raw = archive.read(link["entry_ir"])
            assert hashlib.sha256(raw).hexdigest() == link["entry_ir"]
            entry,state = by_ir[link["entry_ir"]]
            outcomes = {}
            for name,cls in (("dev2",original.Extractor),("dev3",Extractor)):
                model = cls(json.loads(raw),entry,state,{}, {}, None)
                effect, = [e for e in model.own if e["i"] == link["effect"]]
                g = Graph(model,effect,[],"U")
                outcomes[name] = classify(g.export())["feasible"]
            output[link["entry"]] = outcomes
    assert len(output) == 2 and all(o == {"dev2":False,"dev3":True} for o in output.values())
    return output

def regression(runs):
    previous = unpack(PRIOR/"runs.json.gz")
    assert runs.keys() == previous.keys() and len(runs) == 68
    counts = Counter()
    changed = []
    for job, new in runs.items():
        old = previous[job]
        for key in ("sources", "compiler", "semantic_requests", "stages"):
            assert old[key] == new[key],(job,key)
        for a,b in zip(old["entries"],new["entries"],strict=True):
            assert {k:v for k,v in a.items() if k!="decisions"} == {k:v for k,v in b.items() if k!="decisions"}
            counts["entries"] += 1
            for x,y in zip(a["decisions"],b["decisions"],strict=True):
                counts["decisions"] += 1
                for k in ("site","effect","family","kind","basis_sources","redemption_evidence"):
                    assert x.get(k) == y.get(k),(job,b["entry"],k)
                if x["operands"] != y["operands"]:
                    left,right = (d["operands"]["object"] for d in (x,y))
                    assert (x["operands"] | {"object":right}) == y["operands"]
                    before,after = (re.fullmatch(r"unknown_(\d+)\((.*)\)",s) for s in (left,right))
                    assert before and after and before[2] == after[2] and x["graph"] == y["graph"]
                    assert x["values"][left] == y["values"][right] == x["graph"]["decisions"][0]["object"]
                    counts["renumbered_unknowns"] += 1
                if x["graph"] != y["graph"]:
                    counts["changed_graphs"] += 1
                    assert classify(y["graph"]) == dict(feasible=y["feasible"],risk=y["risk"])
                if (x["feasible"],x["risk"]) != (y["feasible"],y["risk"]):
                    changed.append(dict(job=job,entry=b["entry"],site=y["site"],family=y["family"],
                                        old=[x["feasible"],x["risk"]],new=[y["feasible"],y["risk"]]))
    selected = unpack(BASE/"runs.json.gz")
    oldscore = read(BASE/"results.json")
    current = score({k:runs[k] for k in selected})
    for k in ("core","strict_roots","evidence","controls","legal_debits","credits","payees","anonymous_compatibility"):
        assert current[k] == oldscore[k], k
    return dict(counts=counts,changed_answers=changed,legal=current["legal_counts"],regression_roots=current["strict_roots"],
                implementation=current["implementation"],coverage=read(PRIOR/"results.json")["statuses"])


def evaluate(study, runs):
    result = regression(runs)
    assert len(study) == 3
    totals = Counter()
    target = "formal-c4-vader-2021-04-production-v2"
    rows = []
    for job,p in study.items():
        assert p["source"] == dict(links=0,receipts=[])
        totals["entries"] += p["entries"]
        totals["links"] += p["bound"]["links"]
        for r in p["bound"]["receipts"]:
            assert all(e["codegen"] for e in (r["entry"],r["callee"]))
            assert classify(r["graph"]) == dict(feasible=r["feasible"],risk=r["risk"])
            for w in r["records"]:
                assert classify(w["graph"]) == dict(feasible=w["feasible"],risk=w["risk"])
            assert job == target
            rows.append(r)
    assert totals == {"entries":288,"links":62} and len(rows) == 2
    outcomes = {}
    for r in rows:
        key = r["entry"]["signature"]
        holder = {"borrow(uint256,address,address)":"U","borrowForMember(address,uint256,address,address)":"A0"}[key]
        expected = [holder != "U"]
        assert (r["callsite"][0].endswith("/Router.sol") and r["callsite"][1] == 390
                and r["debit"][0].endswith("/Pools.sol") and r["debit"][1] == 180
                and r["credit"][1] == 181 and r["argument_roles"][2] == ("caller" if holder=="U" else "argument[0]"))
        assert r["feasible"] and r["risk"] == expected and r["operands"]["object"] == holder
        record, = r["records"]
        assert record["site"][:2] == [r["entry"]["file"],419] and record["keys"][0][1] == holder
        assert record["fields"][-1] == "collateral" and record["value_path"] and record["risk"] == expected
        outcomes[key] = dict(holder=holder,feasible=True,risk=expected[0],same_position_record=True)
    tables = controls()
    expected_rows = {"independent":{"00":False,"01":True,"10":False,"11":False},
                     "same":{"00":False,"10":False}, "repeat":{"00":False,"01":False,"10":True,"11":False},
                     "disjunction":{"00":True,"01":False,"10":False,"11":False}}
    assert tables["source"] == tables["renamed"] == expected_rows
    accounts = account_controls()
    for k,val in accounts.items():
        n = int(k in ("own","beforeCall","afterCall"))
        assert val == dict(feasible=True,risk=[False],records=n,record_risks=[[False]]*n)
    assert len(accounts) == 7
    key = "vader-h14/AC-LP-COLLATERAL-CONSENT-01"
    root_status = read(PRIOR/"results.json")["roots"].copy()
    assert root_status[key] == "no_matching_witness" and len(root_status) == 57
    root_status[key] = "normal_test_at_call_conditional"
    return dict(default_regression=result, conditional_study=outcomes, call_feasibility=compare_call_paths(),
                experiment_root_status=root_status, experiment_strata=Counter(root_status.values()),
                role_controls=accounts, boolean_controls=tables)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", nargs=2, metavar=("SCANS","STUDY"),type=Path)
    args = ap.parse_args()
    if args.freeze:
        scans, fresh = args.freeze
        runs = {}
        for job in unpack(PRIOR/"runs.json.gz"):
            d = scans/job
            p = read(d/"report.json")
            runs[job] = dict(sources=p["sources"], compiler=p["compiler"], implementation=p["implementation_sha256"],
                             stages={k:dict(status=v["status"],issues=v["issues"]) for k,v in p["detectors"].items()},
                             **read(d/"authorization-graphs.json"))
        study = read(fresh)
    else:
        for path, h in read(HERE/"manifest.json")["sha256"].items():
            assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == h,path
        runs,study = unpack(HERE/"runs.json.gz"), read(HERE/"scenarios.json")
    result = evaluate(study,runs)
    if args.freeze:
        (HERE/"runs.json.gz").write_bytes(gzip.compress(encode(runs),mtime=0))
        for name,content in (("scenarios",study),("results",result)):
            (HERE/(name+".json")).write_text(json.dumps(content,indent=2,ensure_ascii=False)+"\n")
    else:
        assert result == read(HERE/"results.json")
    print(result["default_regression"]["counts"],result["default_regression"]["changed_answers"])
    print(result["conditional_study"])


if __name__ == "__main__":
    main()
