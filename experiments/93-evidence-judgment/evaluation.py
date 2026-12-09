"""Recompute matched target counts, control transitions and reasoning-audit scores."""
import argparse
from collections import Counter
import json
from review import HERE, EXP, OLD, digest, read, freeze


def totals(rows, verdict_field, strict):
    assert set(strict) == {k for k,r in rows.items() if r["gt"] and r[verdict_field]=="confirmed"}
    hits = {int(rows[k]["gt"]) for k,n in strict.items() if n["strict"]}
    return {"alerts":sum(r[verdict_field]=="confirmed" for r in rows.values()),
            "strict_entries":sum(n["strict"] for n in strict.values()), "strict_mechanisms":sorted(hits),
            "control":dict(Counter(r[verdict_field] for r in rows.values() if r["control"])),
            "all":dict(Counter(r[verdict_field] for r in rows.values()))}


def main(write):
    rows=read(HERE/"scores.json")
    base=read(OLD/"scores.json")
    notes=read(HERE/"semantic-review.json")
    assert set(rows)==set(base)
    before=totals(base,"entry_verdict",read(EXP/"91-full-entry-parameter-taint/strict-matches.json"))
    after=totals(rows,"entry_verdict",notes["target_alerts"])
    labels=notes["panel"]
    expected={"31b4eda44b66bf84c4df","64962530fdd2962f975b","0102b2e5e5cd03888699",
              "80907581bfb71de9a142","ad30c2fd8521dc2b3cbc"}
    assert labels.keys()==expected
    axes=("basis","scope","effect")
    assert all(v[a] in ("correct","partial","wrong","unavailable") for v in labels.values() for a in axes)
    reasons={a:dict(Counter(v[a] for v in labels.values())) for a in axes}
    full=sum(all(v[a]=="correct" for a in axes) for v in labels.values())
    transitions=Counter(f"{r['before']} -> {r['entry_verdict']}" for r in rows.values())
    usage=Counter()
    incomplete_params=[]
    for k,r in rows.items():
        rec=read(HERE/"receipts"/(k+".json"))
        for metric in ("input_tokens","output_tokens"):
            usage[metric]+=rec.get("response",{}).get("usage",{}).get(metric,0)
        incomplete_params.extend([k, p] for p in r["incomplete_ids"])
    files = [HERE / name for name in ("manifest.json", "scores.json", "semantic-review.json")]
    files.extend(HERE / "receipts" / (key + ".json") for key in sorted(rows))
    hashes = {str(path.relative_to(HERE)): digest(path.read_bytes()) for path in files}
    passed=(set(before["strict_mechanisms"])<=set(after["strict_mechanisms"])
            and after["strict_entries"]*before["alerts"]>=before["strict_entries"]*after["alerts"]
            and after["control"].get("confirmed",0)<=before["control"].get("confirmed",0)
            and all(r["complete"] for r in rows.values() if r["gt"]))
    summary={"before":before,"after":after,"reasoning_panel":reasons,"panel_all_axes_correct":full,
             "incomplete_params":incomplete_params,"transitions":dict(transitions),"usage":dict(usage),
             "meets_adoption_criteria":passed, "sha256":hashes}
    if write:
        freeze(HERE/"summary.json",summary)
    else:
        assert read(HERE/"summary.json")==summary
    print({key:value for key,value in summary.items() if key != "sha256"})


if __name__=="__main__":
    p=argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--entry", help="Show the two recorded answers and any manual review for one entry")
    args = p.parse_args()
    if args.entry:
        old = read(OLD / "scores.json")
        if args.entry not in old:
            p.error("Unknown entry ID")
        audit = read(HERE / "semantic-review.json")
        comparison = {
            "experiment_92": old[args.entry],
            "experiment_93": read(HERE / "scores.json")[args.entry],
            "semantic_review": audit["panel"].get(args.entry),
            "strict_match_review": audit["target_alerts"].get(args.entry),
        }
        print(json.dumps(comparison, ensure_ascii=False, indent=2))
    else:
        main(args.write)
