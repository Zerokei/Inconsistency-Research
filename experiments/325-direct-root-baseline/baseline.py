"""Rebuild the bounded, adjudicated baseline from archived project runs."""
import argparse
from collections import Counter
from functools import lru_cache
import re
from scan_missing import BUILD, EX, HERE, PREV, ROOT, Path, gzip, json, profiles, read, sha, targets, unpack


def encode(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()


def archive(folder):
    new={}
    for p in sorted(folder.glob("*/report.json")):
        run=read(p)
        new[p.parent.name]=dict(sources=run["sources"],compiler=run["compiler"],implementation=run["implementation_sha256"],
                                stages={k:{"status":s["status"],"issues":s["issues"]} for k,s in run["detectors"].items()},
                                **read(p.with_name("authorization-graphs.json")))
    (HERE/"supplement.json.gz").write_bytes(gzip.compress(encode(new),mtime=0))


@lru_cache
def owners(job,i):
    g=unpack(BUILD/"runs"/job/f"{i:02d}-graph.json.gz")
    return {(e["host_file"],e["host"],e["file"],e["signature"]):(e["owner"],e["codegen"])
            for group in g["groups"] for e in group["entries"]}


def normalized(sig):
    return re.sub(r"\b(?:struct|contract|enum) |\bpayable\b|\s+","",sig)


def build():
    roots=targets()
    prev=unpack(PREV/"runs.json.gz")
    extra=unpack(HERE/"supplement.json.gz")
    alg=read(PREV/"results.json")["implementation"][0]
    builds=profiles()
    assert set(extra)=={f"{j}--{i}" for j,i in builds if i!=1 or j not in prev}
    runs={}
    for (j,i),pr in builds.items():
        b=prev[j] if i==1 and j in prev else extra[f"{j}--{i}"]
        assert b["implementation"]==alg
        assert {(s["path"],s["sha256"]) for s in b["sources"]}=={(s["path"],s["sha256"]) for s in pr["sources"]}
        runs[j,i]=b
    old=read(PREV/"results.json")
    cases=read(EX/"311-production-role-graphs/manifest.json")["development_cases"]
    core={cases[c]["root"]:row for row in old["core"] if row["expected"] for c in cases if
          (cases[c]["job"]==row["job"] or c=="baby" and row["job"]=="with-observer")}
    refs={v["root"]:v for f in BUILD.glob("evaluation/*-reference.json") for v in read(f)}
    review=read(HERE/"review.json")
    rows=[]
    for k,v in roots.items():
        ref=refs[k]
        observed=[]
        for (j,i),b in runs.items():
            if j not in v["scenarios"]:continue
            for entry in b["entries"]:
                e=entry["entry"]
                owner,codegen=owners(j,i).get((e["host_file"],e["host"],e["file"],e["signature"]),(None,None))
                if not any(t["contract"] in (e["host"],owner) and
                           (normalized(t["function"])==normalized(e["signature"]) if "(" in t["function"] else
                            t["function"]==e["signature"].split("(")[0]) for t in ref["entries"]):
                    continue
                ds=entry["decisions"]
                observed.append(dict(job=j,profile=i,entry=e,bytecode=codegen,
                                     risk=sum(d["risk"]==[True] for d in ds),decisions=len(ds),
                                     missing_receipts=sum(s["choice"] is None for s in entry["semantic_sites"]),
                                     limits=entry["limitations"]))
        if k in old["strict_roots"] and old["strict_roots"][k]:
            status="source_bytecode"
            note="324 的严格同根因回归已通过。"
        elif k in core:
            d=core[k]
            assert d["feasible"] and d["risk"]==[True]
            matching=[x for x in observed if x["entry"]["host"]==d["host"] and x["entry"]["signature"].split("(")[0]==d["entry"]]
            assert matching, k
            if d["job"]=="with-observer":
                assert any(x["bytecode"] for x in matching) and old["controls"]["unbound_observer_joined"] is False
                status="instance_bytecode"
                note="仅额外提供经核验的部署实例时，才取得同根因图见证。"
            elif any(x["bytecode"] for x in matching):
                status="source_bytecode"
                note="324 的开发见证与有字节码的实际宿主匹配。"
            else:
                assert all(x["bytecode"] is False for x in matching)
                status="typed_only"
                note="图命中原操作；原配置仅有类型编译。"
        else:
            status="no_matching_witness"
            note=review[k][1]
        rows.append(dict(root=k,project=v["project"],findings=v["findings"],scenarios=v["scenarios"],family=v["previous_family"],
                         status=status,observation=note,bottleneck=review[k][0] if k in review else None,entries=observed))
    assert len(rows)==57 and len(core)==5 and set(review)=={r["root"] for r in rows if r["status"]=="no_matching_witness"}
    return dict(registry_version=412,revision=2,scenarios=len({j for j,i in runs}),profiles=len(runs),fresh=len(extra),
                statuses=dict(Counter(r["status"] for r in rows)),bottlenecks=dict(Counter(x[0] for x in review.values())),roots=rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--freeze",type=Path)
    args=parser.parse_args()
    if args.freeze:
        archive(args.freeze)
        result=build()
        (HERE/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    else:
        result=build()
        assert result==read(HERE/"results.json")
        for f,digest in read(HERE/"manifest.json")["sha256"].items():
            assert sha((ROOT/f).read_bytes())==digest,f
    print(result["statuses"],result["bottlenecks"],result["profiles"])
