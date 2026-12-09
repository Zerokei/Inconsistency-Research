"""Compare normal CLI outputs to frozen evaluation identities after scanning."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path

from replay import EX, ROOT, jobs
from scanner.authorization.rule import classify

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def cut(decision, conditions):
    graph = deepcopy(decision["graph"])
    for op,left,right in conditions:
        graph["path"].append(len(graph["terms"]))
        graph["terms"].append([op,decision["values"][left],decision["values"][right]])
    return classify(graph)


def collect(folder):
    bundle = {}
    for job in [*jobs(),"with-observer"]:
        report = read(folder/job/"report.json")
        bundle[job] = dict(sources=report["sources"],compiler=report["compiler"],implementation=report["implementation_sha256"],
                           config=report["config_sha256"], instance=report["run_config"].get("instance_state_sha256"),
                           stages={k:dict(status=v["status"],issues=v["issues"]) for k,v in report["detectors"].items()},
                           **read(folder/job/"authorization-graphs.json"))
    return bundle


def score(bundle):
    verified = set()
    def select(job,host,signature):
        decisions = [d for r in bundle[job]["entries"] if r["entry"]["host"]==host and
                     (r["entry"]["signature"]==signature or r["entry"]["signature"].split("(")[0]==signature)
                     for d in r["decisions"]]
        for d in decisions:
            fingerprint = digest(encode(d["graph"]))
            if fingerprint not in verified:
                assert classify(d["graph"])=={k:d[k] for k in ("feasible","risk")}, (job,host,signature)
                verified.add(fingerprint)
        return decisions

    positive = read(EX/"315-role-graph-regression/positive-reference.json")
    evidence = {}
    for identity,r in positive["evidence"].items():
        op = r["operands"]
        obj = next(op[k] for k in ("holder","beneficiary","destination","payload","instance","spender") if k in op)
        scope = {"C1":[op.get("target")],"E2":[op.get("asset"),op.get("payer")],
                 "C2":[op["token"]] if "token" in op else [],"E3":[op["issuer"]] if "issuer" in op else []}.get(r["family"],[])
        ds = select(r["key"][0],r["host"],r["signature"])
        evidence[identity] = any(d["family"]==r["family"] and d["site"]==r["at"] and d["operands"]["object"]==obj
                                 and (not scope or d["operands"]["scope"][-len(scope):]==scope)
                                 and d["risk"]==[True] for d in ds)
    roots = {k:any(evidence[i] for i in v["evidence_ids"]) for k,v in positive["roots"].items() if v["strict"]}
    sites = read(EX/"317-credit-decider-panel/sites.json")
    credits = []
    for s in sites:
        ds = [d for d in select(s["job"],s["host"],s["entry"]) if d["family"]=="E3" and d["site"][:2]==[s["file"],s["line"]]]
        credits.append("risk" if any(d["risk"]==[True] for d in ds) else "covered" if any(d["feasible"] for d in ds) else "no_decision")
    roots.update({"13":"risk" in credits[:2],"31":credits[2]=="risk"})
    legal = {}
    for r in read(EX/"315-role-graph-regression/legal-sources.json"):
        ds = [d for d in select(r["job"],r["host"],r["signature"]) if d["family"]=="E1" and d["site"]==r["at"]]
        key = "/".join((r["job"],r["host"],r["signature"]))
        old = baseline[key]["status"]
        state = "risk" if any(d["risk"]==[True] for d in ds) else "no_risk" if any(d["feasible"] for d in ds) else "no_obligation"
        legal[key] = [old,state]

    m = read(EX/"311-production-role-graphs/manifest.json")["development_cases"]
    spec = [
        ("maia","VirtualAccount","payableCall","instruction",101,True),
        ("maia","VirtualAccount","call","instruction",74,False),
        ("baby","BabySmartRouter","swapExactTokensForTokens","executed market",266,True),
        ("baby","BabySmartRouter","swapExactTokensForTokens","registered market",266,False),
        ("reaper","ReaperVaultV2","withdraw","debit",288,True),
        ("reaper","ReaperVaultV2","redeemAll","debit",288,False),
        ("anyswap","AnyswapV4Router","anySwapOutExactTokensForNativeUnderlyingWithPermit","destination",138,True),
        ("anyswap","AnyswapV4Router","anySwapOutExactTokensForNativeUnderlyingWithPermit","spender",138,False),
        ("anyswap","AnyswapV4Router","anySwapOutExactTokensForNativeUnderlying","destination",138,False),
        ("signed-control","AnyswapV6ERC20","transferWithPermit","ledger destination",457,False),
        ("pool","Vault","mintYieldFee","issuance",1123,True),("pool","Vault","deposit","issuance",1123,False)]
    core = []
    controls = {}
    for case,host,fn,kind,line,expected in spec:
        job = "with-observer" if case=="baby" else case if case=="signed-control" else m[case]["job"]
        ds=[d for d in select(job,host,fn) if d["kind"]==kind and d["site"][1]==line]
        assert ds, (host,fn,kind)
        d=ds[0]
        if case=="pool" and fn=="deposit":
            idle="asset().balanceOf(S)"
            ans=cut(d,[("eq",idle,"0"),(">","A0","0")])
            controls["idle_covers_deposit"]=cut(d,[(">=",idle,"A0"),(">","A0","0")])
        elif case=="signed-control":
            ans=cut(d,[("ne","U","A0"),("ne","U","A1"),("ne","A0","A1")])
        else:
            ans=classify(d["graph"])
        core.append(dict(job=job,host=host,entry=fn,kind=kind,site=d["site"],expected=expected,**ans))
    source_only = bundle[m["baby"]["job"]]
    controls["unbound_observer_reported"] = any("未绑定的外部实例" in msg for msg in source_only["stages"]["C2"]["issues"])
    controls["unbound_observer_joined"] = any(d["kind"]=="executed market" for d in select(m["baby"]["job"],"BabySmartRouter","swapExactTokensForTokens"))

    prior=read(EX/"322-e3-auto-payee-regression/results.json")["panel"]
    old_entries=read(EX/"320-credit-bound-payee-regression/results.json")["panel"]
    panel={}
    for host,old in prior.items():
        entry=old_entries[host]["entry"]
        job=next(j for j in jobs() if any(r["entry"]["host"]==host and r["entry"]["signature"]==entry for r in bundle[j]["entries"])
                 and (host not in ("Vader","Router") or "2021-04" in j))
        ds=[d for d in select(job,host,entry) if d["family"]=="E3"]
        panel[host]=[]
        for prev in old["automatic"]:
            matches=[d for d in ds if d["effect"]==prev["effect"] and d["site"][:3]==prev["location"]]
            panel[host].append(dict(effect=prev["effect"],site=prev["location"],old=prev["risk"],
                                    risk=any(d["risk"]==[True] for d in matches) if matches else None))
            for d in matches:
                if any(s.startswith("bound payment") for s in d["basis_sources"]):
                    g=deepcopy(d["graph"])
                    g["bases"]=[b for b,s in zip(g["bases"],d["basis_sources"],strict=True) if not s.startswith("bound payment")]
                    controls[f"remove_bound_payment/{host}/{d['effect']}"]=classify(g)
                if host=="MintableAutoCompundRelockBonus" and d["site"][1]==25:
                    g=deepcopy(d["graph"])
                    for b,s in zip(g["bases"],d["basis_sources"],strict=True):
                        if not s.startswith("self receipt"):
                            continue
                        outer,=b["when"]
                        op,guards,equality=g["terms"][outer]
                        equal,left,right=g["terms"][equality]
                        assert op=="and" and equal=="eq" and d["values"]["S"] in (left,right)
                        g["path"].extend([guards,len(g["terms"])])
                        g["terms"].append(["ne",left,right])
                    controls["fees_paid_externally"]=classify(g)
    anon = read(EX/"323-decision-coverage-graph/graphs.json")
    ref = read(EX/"323-decision-coverage-graph/results.json")
    matched = {name:classify(graph)==ref["answers"][name] for name,graph in zip(ref["batch_order"],anon,strict=True)}
    semantic={s["request_sha256"]:s["status"] for v in bundle.values() for s in v["semantic_requests"]}
    return dict(runs=len(bundle),rescored_graphs=len(verified),anonymous_compatibility=matched,entries=sum(len(b["entries"]) for b in bundle.values()),strict_roots=roots,
                evidence=evidence,core=core,controls=controls,legal_debits=legal,
                legal_counts=dict(Counter(v[1] for v in legal.values())),credits=credits,payees=panel,
                semantic=dict(Counter(semantic.values())),implementation=sorted({v["implementation"] for v in bundle.values()}))


baseline=read(EX/"315-role-graph-regression/314-quick.json")["production"]


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--freeze",type=Path,help="raw CLI output directory to archive; omit for read-only verification")
    args=parser.parse_args()
    archive=HERE/"runs.json.gz"
    if args.freeze:
        bundle=collect(args.freeze)
        archive.write_bytes(gzip.compress(encode(bundle),mtime=0))
        result=score(bundle)
        (HERE/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    else:
        bundle=json.loads(gzip.decompress(archive.read_bytes()))
        result=score(bundle)
        assert result==read(HERE/"results.json")
        for path,sha in read(HERE/"manifest.json")["sha256"].items():
            assert digest((ROOT/path).read_bytes())==sha,path
    print(json.dumps(dict(runs=result["runs"],entries=result["entries"],roots=sum(result["strict_roots"].values()),
                          obligations=sum(result["evidence"].values()),development=sum(x["feasible"] and x["risk"]==[x["expected"]] for x in result["core"]),
                          legal=result["legal_counts"],semantic=result["semantic"]),ensure_ascii=False))
