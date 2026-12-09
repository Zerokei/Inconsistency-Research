"""Compare completed responses to the specialist baseline with separate post-run root adjudications."""
import argparse
from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location

from batch import HERE, BASE, PATCH, bind, read, encode, freeze, artifacts


def load_reader():
    spec = spec_from_file_location("archived_225_receipt", HERE.parent/"221-debit-taint/score.py")
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    reader.HERE = HERE
    return reader


def evaluations(inspect=False):
    for name, raw in artifacts().items():
        bind((HERE/name).read_bytes()==raw,name)
    manifest, inputs, inventory = [read(HERE/name) for name in ("manifest.json","inputs.json","inventory.json")]
    historical = read(BASE/"results.json")["entries"]
    patch = {r["task"]:r for r in read(PATCH/"results.json")["entries"] if r.get("task")}
    notes = read(HERE/"adjudications.json") if (HERE/"adjudications.json").exists() else {}
    reader = load_reader()
    rows,alerts = [],set()
    for r,b in zip(inventory,historical,strict=True):
        family, k = r["family"], r["task"]
        bind(b["name"]==r["host"]+"."+r["entry"].split("(")[0] and b["family"]==family,"entry identity")
        if family=="order":
            bind((r["line"],r["source"])==(b["line"],b["source"]),"order identity")
        historical_key = r["specialist_task"]
        h = b["specialist"] or {}
        if historical_key in patch:
            old = patch[historical_key]
            bind(b["gt"]==old["mechanism"] and old["entry"]==r["entry"],"restored target")
            h = dict(state="completed",verdict=old["status"],judgment="target")
        else:
            bind(b["specialist_task"]==historical_key,"specialist identity")
        row = dict(family=family, name=b["name"], source=r["source"], kind=b["kind"],gt=b["gt"],
                   task=k, specialist_task=historical_key, specialist_state=h.get("state",r["state"]),
                   specialist_verdict=h.get("verdict"),specialist_judgment=h.get("judgment"),
                   state=r["state"],verdict=None,judgment=None)
        if k:
            path = HERE/"receipts"/(k+".json")
            if not path.exists():
                bind(inspect,"missing receipt")
                row["state"]="awaiting"
            else:
                state,reply,outside=reader.receipt(k,inputs[k],manifest)
                row.update(state=state,reply=reply,citations_outside=outside)
                if reply and reply.get("source_lines") and not outside:
                    row.update(state="completed",verdict=reply["verdict"])
                elif reply:
                    row["state"]="citation_failure"
                if not inspect:
                    bind(row["state"]!="started","in-flight receipt")
                if row["verdict"]=="confirmed":
                    alerts.add(k)
                    if not inspect:
                        note=notes[k]
                        bind(note["judgment"] in {"target","other_tp","false_positive","pending"} and note["rationale"],"adjudication missing")
                        bind(note["judgment"]!="target" or row["kind"]=="gt","root match outside scope")
                        row["judgment"]=note["judgment"]
        rows.append(row)
    if not inspect:
        bind(set(notes)==alerts,"adjudication coverage")
        bind({p.stem for p in (HERE/"receipts").glob("*.json")}==set(inputs),"receipt inventory")
    return rows


def metrics(rows,prior=False):
    counts=Counter()
    controls=Counter()
    roots=defaultdict(list)
    for r in rows:
        prefix="specialist_" if prior else ""
        verdict=r[prefix+"verdict"]
        state=r[prefix+"state"]
        j=r[prefix+"judgment"]
        if r["kind"]=="gt":
            hit=j=="target"
            roots[r["gt"]].append(hit)
            counts["TP" if hit else "FN"]+=1
        if r["kind"]=="control":
            controls[verdict or state]+=1
        if verdict=="confirmed":
            counts[j]+=1
    return dict(target_entries=counts["TP"]+counts["FN"],TP=counts["TP"],FN=counts["FN"],FP=counts["false_positive"],
                Other_TP=counts["other_tp"],pending_alerts=counts["pending"],mechanism_denominator=len(roots),
                mechanism_hits=sorted(k for k,v in roots.items() if all(v)),control_states=dict(controls))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--freeze",action="store_true")
    cli.add_argument("--inspect",action="store_true")
    args=cli.parse_args()
    rows=evaluations(args.inspect)
    if args.inspect:
        for row in rows:
            if row["task"]:
                print(row["task"],row["family"],row["name"],row["gt"],row["state"],row["verdict"])
    else:
        scores={}
        for family in ("debit","order"):
            fam=[r for r in rows if r["family"]==family]
            scores[family]=dict(shared=metrics(fam),specialist=metrics(fam,True),
                                outcomes=dict(Counter(r["verdict"] or r["state"] for r in fam if r["task"])))
        passed=all(s["shared"]["TP"]==s["specialist"]["target_entries"] and
                   s["shared"]["mechanism_hits"]==s["specialist"]["mechanism_hits"] for s in scores.values())
        payload=encode(dict(recall_acceptance=passed,families=scores,entries=rows))
        if args.freeze:
            freeze(HERE/"results.json",payload)
        else:
            bind((HERE/"results.json").read_bytes()==payload,"changed verdicts")
        print(scores)
