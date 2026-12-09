"""Offline workload comparison on registry 203. No model or chain interaction."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import statistics

from accounting import accounting, family
from cohort import load_cohort, ROOT
from solidity import parse
from validate import summarize

HERE = Path(__file__).resolve().parent
GROUPS = ("registered", "runtime", "comparable67")
MEASURES = ("mutable", "local_debit", "nonself_possible", "no_quantity_match", "no_owner_match")
def encoded(value):
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"

def measure_source(unit, *, normalize):
    source = (ROOT / unit["paths"][0]).read_text()
    decls = parse(source)["contracts"]
    by_name = {c["name"]: c for c in decls}
    compatible = {b["name"] for n in unit["names67"] if n in by_name for b in family(n, by_name)}
    excluded = {c["name"] for c in decls if re.search("mock|harness|^test|test$",c["name"],re.I)
                or any(section["start_line"] <= c["start_line"] <= section["end_line"]
                       for section in unit["dependency_only"])}
    rows = {}
    def observe(c,f,prior,flags,flows=(),signals=None):
        k = (c["name"],f["start_line"],f["end_line"],f["signature"])
        if k not in rows:
            raw = source[f["start_offset"]:f["end_offset"]]
            rows[k] = {"hash":sha256(raw.encode()).hexdigest(), "buckets":defaultdict(set),
                       "effects":defaultdict(set), "parameters":[p["name"] for p in f["parameters"]]}
        for g in prior:
            rows[k]["buckets"][g].update(flags)
            rows[k]["effects"][g].update((d.owner,d.site,(signals or {}).get(d,"self")) for d in flows)

    for c in decls:
        if c["kind"] != "contract" or c["name"] in excluded:
            continue
        lineage = family(c["name"],by_name)
        prior = ["registered"]
        if unit["runtime_active"]:
            prior.append("runtime")
        if unit["active"] and c["name"] in compatible:
            prior.append("comparable67")
        for f in c["functions"]:
            if (f["kind"] not in {"constructor","modifier"} and f["name"] != c["name"] and f["has_body"]
                    and f["visibility"] in {"public","external"} and not f["readonly"]):
                observe(c,f,prior,{"mutable"})
        for decl,f,signals,flows in accounting(lineage, normalize):
            if decl["name"] in excluded:
                continue
            flags = {"local_debit","mutable"}
            if signals:
                flags.add("nonself_possible")
            if set(signals.values()) & {"owner_only","no_match"}:
                flags.add("no_quantity_match")
            if "no_match" in signals.values():
                flags.add("no_owner_match")
            observe(decl,f,prior,flags,flows,signals)
    return rows


def aggregate(tables):
    projects = {}
    for project, entries in sorted(tables.items()):
        counts = Counter(m for flags in entries.values() for m in flags)
        assert all(counts[a] >= counts[b] for a,b in zip(MEASURES,MEASURES[1:]))
        projects[project] = {m:counts[m] for m in MEASURES}
    distributions = {}
    for m in MEASURES:
        values = sorted(p[m] for p in projects.values())
        distributions[m] = dict(total=sum(values), mean=round(statistics.mean(values),3),
                    median=statistics.median(values),p90=values[math.ceil(.9*len(values))-1],
                    p95=values[math.ceil(.95*len(values))-1],maximum=max(values),zero=values.count(0))
    return {"projects":projects,"distributions":distributions}


def evaluation(observed):
    # Known mechanism entry/ledger keys and controls are joined only after the census.
    targets = json.loads((HERE/"checks.json").read_text())
    results = []
    for t in targets:
        matched = defaultdict(list)
        for (digest,decl,start,end,sig), data in observed.items():
            if digest != t["sha"] or decl != t["contract"] or sig.split("(")[0] != t["entry"] or not start<=t["line"]<=end:
                continue
            for g,flags in data["buckets"].items():
                owner = t["owner"]
                if owner in data["parameters"]:
                    owner = "#" + str(data["parameters"].index(owner))
                bound = {evidence for key,line,evidence in data["effects"][g]
                         if key==owner and line in t["debit_lines"]}
                effect_bound = bool(bound)
                matched[g].append(dict(entry=True,owner_and_debit_site=effect_bound, site_evidence=sorted(bound),
                    site_priority=bool(bound & {"no_match","owner_only"}),
                    enters_priority="no_quantity_match" in flags, any_local_debit="local_debit" in flags,
                    no_owner_match="no_owner_match" in flags))
        results.append({**t,"observed":dict(matched)})
    return results


def run(cohort, normalize):
    tables={g:defaultdict(dict) for g in GROUPS}
    observed={}
    sample_frame={}
    origins=defaultdict(lambda:defaultdict(set))
    with ProcessPoolExecutor(max_workers=3) as pool:
        for unit,rows in zip(cohort["units"],pool.map(partial(measure_source, normalize=normalize),cohort["units"]),strict=True):
            p=unit["project"]
            for group,include in zip(GROUPS,[True,unit["runtime_active"],unit["active"]],strict=True):
                if include:
                    tables[group].setdefault(p,{})
            for (name,start,end,sig),row in rows.items():
                observed[unit["sha"],name,start,end,sig]=row
                if "no_quantity_match" in row["buckets"].get("runtime", ()):
                    sample_id = sha256(("69-runtime-sample-v1|"+p+"|"+name+"|"+row["hash"]).encode()).hexdigest()
                    sample_frame.setdefault(sample_id,dict(id=sample_id, path=unit["paths"][0], declaration=name,
                        signature=sig, start=start, end=end, effects=sorted(row["effects"]["runtime"])))
                for group,flags in row["buckets"].items():
                    tables[group][p].setdefault((name,row["hash"]),set()).update(flags)
                    if "no_quantity_match" in flags:
                        keys={k for k,_,e in row["effects"][group] if e in {"no_match","owner_only"}}
                        origins[group][(p,name,row["hash"])].update(keys)
    data={g:aggregate(t) for g,t in tables.items()}
    for group,rows in origins.items():
        kinds = Counter()
        for keys in rows.values():
            if any(k.startswith("#") or k == "@origin" for k in keys):
                kinds["includes_entry_parameter_or_tx_origin"] += 1
            elif keys == {"@contract"}:
                kinds["contract_inventory_only"] += 1
            else:
                kinds["other_storage_expression_or_unknown"] += 1
        data[group]["priority_owner_sources"] = dict(kinds)
        assert sum(kinds.values()) == data[group]["distributions"]["no_quantity_match"]["total"]
    sample=[sample_frame[k] for k in sorted(sample_frame)[:12]]
    data["sample_ids"]=[r["id"] for r in sample]
    data["checks"]=evaluation(observed)
    return data, sample

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild",action="store_true",help="write artifacts; default compares with saved results")
    parser.add_argument("--sample-context",type=Path,help="show the twelve frozen statistical review examples in a local file")
    args=parser.parse_args()
    cohort=load_cohort()
    original, original_sample = run(cohort, False)
    data, sample = run(cohort, True)
    if args.sample_context:
        args.sample_context.write_text(encoded(sample))
    # Review sample was drawn before correcting the comparison syntax.
    baseline_review = summarize(original, "sample-review.json")
    data["first_pass"] = {g: original[g]["distributions"] for g in GROUPS}
    data["first_pass"]["sample_ids"] = [r["id"] for r in original_sample]
    data["first_pass"]["evaluation"] = baseline_review
    original_sample_ids = set(original["sample_ids"])
    data["first_pass"]["sample_still_in_first_twelve"] = sorted(original_sample_ids & set(data["sample_ids"]))
    data["evaluation"] = summarize(data, "sample-normalized.json")
    cohort.update(question="第三方同质化代币及份额扣减入口的候选工作量与已登记机制的回溯匹配",
        budget="本地全登记 buggy 源码，3 个离线进程，零网络、零模型，无提示词",
        counting="每项目、声明合约及入口实现源码哈希计一次，含零项目。只统计本地账本效果；已知标签只在扫描后连接。",
        checks_sha256=sha256((HERE/"checks.json").read_bytes()).hexdigest(),
        source_reader="同源码内声明、继承和内部调用。显式依赖段只提供上下文，不能独立触发；跨文件继承、外部调用与非标准账本未展开。",
        prior_evaluations={str(item.relative_to(ROOT)): sha256(item.read_bytes()).hexdigest() for item in [
             HERE.parent / "68-public-substep-gt-scope/matrix.json",
             HERE.parent / "67-public-substep-frequency/results.json",
             HERE.parent / "62-protected-object-role-contrast-audit/results/object-role-audit-v1.json"]},
        retrospective_evidence_sha256={name:sha256((HERE/name).read_bytes()).hexdigest() for name in
                    ["reference.json","checks.json","sample-review.json","sample-normalized.json","parser_check.json"]},
        code_sha256={name:sha256((HERE/name).read_bytes()).hexdigest() for name in
                     ["accounting.py","cohort.py","solidity.py","census.py","validate.py","parser_check.py"]})
    for f,value in [("manifest.json",cohort),("results.json",data)]:
        path=HERE/f
        out=encoded(value)
        if args.rebuild:
            path.write_text(out)
        elif path.read_text()!=out:
            raise ValueError(f+" differs")
    for g in GROUPS:
        print(g,len(data[g]["projects"]),{m:data[g]["distributions"][m]["total"] for m in MEASURES})
    for t in data["checks"]:
        print(t["id"],t["entry"],t["observed"].get("runtime"))

if __name__=="__main__":
    main()
