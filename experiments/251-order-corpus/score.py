"""Verify immutable receipts, compare their judgments and deduplicate registered roots."""
from collections import Counter
import argparse
import gzip
import json
from pathlib import Path
import sys
from compare import HERE, EXP, ROOT, cfg, CONFIG, PROMPT, read, sha, encode, valid_receipt, frozen

PRIOR = EXP/"234-economic-taint-regression"
DEV = EXP/"250-inline-encoded-order"


def results():
    for p,digest in read(HERE/"source-pins.json").items():
        assert sha((ROOT/p).read_bytes())==digest, p
    batch = read(HERE/"verified-comparison.json")
    dispatch = read(HERE/"comparison.json")
    assert batch["queue"]==dispatch["queue"]
    projected = read(EXP/"248-economic-credit-corpus/results.json")
    edition = read(EXP/"248-economic-credit-corpus/v2/release.json")
    assert edition["score_sha256"] == sha((EXP/"248-economic-credit-corpus/results.json").read_bytes())
    notes = read(HERE/"adjudications.json")
    assert set(notes)==set(batch["queue"])
    previous = {r["task"]:r for r in read(PRIOR/"results.json")["primary"] if r["family"]=="order" and r["task"]}
    historical = read(PRIOR/"adjudications.json")
    old_packets = read(PRIOR/"inputs.json")
    decisions = {}
    groups = Counter()
    old_roots=set()
    for r in batch["entries"]:
        if not r.get("new",{}).get("request"): continue
        h=r["new"]["request"]
        if r["group"]=="production": groups[r["comparison"]]+=1
        if h in decisions:
            assert r["group"]=="legacy_panel" or any(o["group"]=="legacy_panel" and o["new"]["request"]==h for o in batch["entries"])
            continue
        group, p, verdict, cls, root = None,None,None,None,None
        if h in notes or r.get("identical_receipt"):
            if h in notes:
                note=notes[h]
                wire=gzip.decompress((HERE/batch["queue"][h]).read_bytes())
                p=HERE/"receipts"/(h+"-taint.json")
                assert len(read(p)["attempts"])==1
                assert all(sha((ROOT/name).read_bytes())==d for name,d in note["sources"].items())
                group="new_review"
                root=note["root"]
            else:
                p=ROOT/r["identical_receipt"]
                assert p.parent.parent==DEV
                wire=(DEV/"request.json").read_bytes()
                note=read(DEV/"adjudication.json")
                assert sha((ROOT/note["reference"]).read_bytes())==note["reference_sha256"]
                group="exact_archive"
                root=note["case"]+"/"+note["finding"]
            frozen.taint_budget.check_request(wire,h)
            assert valid_receipt(p,wire)
            frozen.baseline.HERE=p.parent.parent
            outcome=frozen.baseline.inspect({h:wire},{h:json.loads(json.loads(wire)["input"])})[h]
            answer=outcome["answer"]
            assert outcome["status"]=="valid" and answer["verdict"]==note["verdict"]=="confirmed"
            assert sha(p.read_bytes())==note["receipt_sha256"]
            if h in notes:
                assert note["claim"]==answer["authorization"] and note["cited_lines"]==answer["source_lines"]
            cls,verdict=note["classification"],answer["verdict"]
        elif r.get("historical_budget_receipt"):
            p=ROOT/r["historical_budget_receipt"]
            task=p.stem
            original=frozen.baseline.original_body(old_packets[task],PROMPT,CONFIG,CONFIG["max_output_tokens"])
            assert r["comparison"]=="unchanged" and sha(original)==r["new"]["historical_budget_request"]
            assert sha(frozen.taint_budget.prepare_request(original))==h and valid_receipt(p,original)
            hist=previous[task]
            assert hist["receipt_sha256"]==sha(p.read_bytes()) and hist["state"]=="valid"
            cls,verdict=hist["classification"],hist["verdict"]
            root=str(hist["gt"]) if hist["gt"] is not None else None
            if cls:
                note=historical[task]
                assert cls==note["classification"] and sha((ROOT/note["reference"]).read_bytes())==note["reference_sha256"]
                if cls=="TP": old_roots.add(root)
                if cls in ("FP","pending"): root=task
            group="archived_4000_only"
        else:
            assert r["comparison"]=="unchanged"
            group="skipped_unchanged"
        decisions[h]=dict(group=group,host=r["host"],entry=r["entry"],verdict=verdict,classification=cls,
                          root=root,receipt=str(p.relative_to(ROOT)) if p else None,receipt_sha256=sha(p.read_bytes()) if p else None)
    tp={v["root"] for v in decisions.values() if v["classification"]=="TP"}
    fp={v["root"] for v in decisions.values() if v["classification"]=="FP"}
    pending={v["root"] for v in decisions.values() if v["classification"]=="pending"}
    other={v["root"] for v in decisions.values() if v["classification"]=="Other_TP"}
    targets=set(cfg["targets"])
    assert old_roots==set(read(EXP/"238-economic-taint-budget-replay/v1/release.json")["families"]["order"]["target_findings"])
    assert tp<=targets and {r["new"]["request"] for r in batch["entries"] if r["group"]=="production"}==set(decisions)
    assert all(any(v["classification"]=="TP" and v["root"]=="166" and v["entry"].startswith(name+"(")
                   for v in decisions.values()) for name in ("mintSynth","mintFungible"))
    registry=gzip.decompress((ROOT/cfg["registry"]).read_bytes())
    assert sha(registry)==cfg["registry_sha256"] and json.loads(registry)["registry_version"]==cfg["registry_version"]
    sys.path.insert(0,str(EXP/"245-uncovered-economic-authorization"))
    from scanner_baseline import published_matrix
    matrix=published_matrix()
    old_covered={str(r["id"]) for r in matrix["rows"] if r["hits"]} | set(map(str,projected["covered"]))
    assert len(old_covered)==projected["scanner_projection"][0]
    assert targets<={str(r["id"]) for r in matrix["rows"]}
    return dict(registry_version=cfg["registry_version"],projects=batch["projects"],cases=batch["cases"],units=len(batch["units"]),
                static_states=dict(Counter(u["state"] for u in batch["units"])),production_entries=sum(u["production"] for u in batch["units"]),
                extra_panel_entries=sum(u["legacy_panel"] for u in batch["units"]),truncated_entries=sum(u["truncated"] for u in batch["units"]),
                extraction_errors=len(batch["errors"]),production_comparison=dict(groups),
                production_old=sum(r["group"]=="production" and bool(r.get("old")) for r in batch["entries"]),
                production_new=sum(r["group"]=="production" and bool(r.get("new")) for r in batch["entries"]),
                all_scope_comparison=dict(Counter(r["comparison"] for r in batch["entries"])),
                unique_requests=len(decisions),review_groups=dict(Counter(v["group"] for v in decisions.values())),
                verdicts=dict(Counter(v["verdict"] or "no_review" for v in decisions.values())),
                TP=sorted(tp),Other_TP=sorted(other),FP=sorted(fp),FN=sorted(targets-tp),pending=sorted(pending),
                delta_vs_v1=sorted(tp-old_roots),delta_vs_250=sorted(tp-old_roots-{cfg["targets"][-1]}),
                adjudicated_precision=[len(tp),len(tp)+len(fp)],target_recall=[len(tp & targets),len(targets)],
                dataset_coverage=[len(tp|other),len(matrix["rows"])],
                published=len(old_covered),scanner_projection=[len(old_covered|tp|other),len(matrix["rows"])],reviews=decisions)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("mode",choices=["freeze","verify"])
    mode=cli.parse_args().mode
    result=results()
    if mode=="freeze": frozen.freeze(HERE/"results.json",encode(result))
    else: assert read(HERE/"results.json")==result
    print(json.dumps({k:v for k,v in result.items() if k!="reviews"},ensure_ascii=False,indent=2))
