"""Score reviewer dispositions for all confirmed effects against the frozen paired requests."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import runpy

runner = runpy.run_path(str(Path(__file__).with_name("trial.py")))
HERE, EXP, pin, read, sha, stage, validate_taint, freeze = (
    runner[name] for name in ("HERE", "EXP", "pin", "read", "sha", "stage", "validate_taint", "freeze")
)


def delta(before, after):
    return dict(added=sorted(after-before), lost=sorted(before-after), retained=sorted(before & after))


def score():
    spec = read(HERE / "manifest.json")
    measured = read(HERE / "outcomes.json")
    targets = set(spec["targets"])
    sources = read(HERE/"evaluation-sources.json")
    assert set(sources)==targets
    for name, source in sources.items():
        path = EXP.parent/source["path"]
        assert sha(path.read_bytes())==source["file_sha256"]
        assert any(f["id"]==name.split("/")[1] for f in read(path)["findings"])
    labels = {}
    with (HERE / "judgments.tsv").open() as f:
        for line in csv.DictReader(f, delimiter="\t"):
            key = (line["arm"], line["task_suffix"], int(line["effect_index"]))
            assert line["class"] in {"TP", "FP", "Other_TP", "Extra", "Related"} and line["basis"]
            labels.setdefault(key, []).append((line["class"], line["root"]))

    roots = {arm:{k:set() for k in ("TP", "FP", "Other_TP", "Extra")} for arm in ("old","new")}
    both_valid = {arm:{k:set() for k in roots[arm]} for arm in roots}
    statuses = {arm:Counter() for arm in roots}
    candidates = spec["candidates"]
    assert len(targets)==13 and len(measured)==len(candidates)==len({r["task"][-8:] for r in candidates})==91
    expected_receipts = set()
    route_counts = Counter()
    for row in candidates:
        task = row["task"]
        outcome = measured[task]
        path = HERE/"packets"/(task+".json")
        assert row["packet_sha256"]==sha(path.read_bytes())
        packet = read(path)
        directory = pin(row["decider_cache"]).parent if row["decider_cache"] else HERE/"decider"
        raw, decision = stage.inspect_packet(packet, directory)
        assert sha(raw)==row["decider_sha256"] and decision["status"]==outcome["status"]=="answered"
        route = decision["route"]
        assert route==outcome["route"] and decision["choice"]==outcome["choice"]
        route_counts[route] += 1
        assert set(outcome["arms"]) == (set(roots) if route=="taint" else set())
        pair_valid = route=="taint" and all(a["status"]=="valid" for a in outcome["arms"].values())
        for arm, receipt in outcome["arms"].items():
            req = row["arms"][arm]
            path = pin(receipt["receipt"])
            if req["cache"]:
                assert receipt["receipt"]==req["cache"]
            else:
                assert path == HERE/"receipts"/(req["sha256"]+"-taint.json")
                expected_receipts.add(path.name)
                assert len(read(path)["attempts"])==1
            status, answer = validate_taint(path, packet, req["sha256"])
            assert status == receipt["status"] and answer == receipt["answer"]
            statuses[arm][status]+=1
            assert status not in {"dispatching","missing"}
            if not answer:
                continue
            for idx, effect in enumerate(answer["effects"]):
                if effect["verdict"] != "confirmed":
                    continue
                for label, root in labels.pop((arm, task[-8:], idx)):
                    if label == "Related":
                        assert root in targets
                    else:
                        assert (root in targets)==(label=="TP")
                        roots[arm][label].add(root)
                        if pair_valid:
                            both_valid[arm][label].add(root)
    assert not labels
    assert expected_receipts == {p.name for p in (HERE/"receipts").glob("*-taint.json")}
    assert route_counts["taint"]+route_counts["defer"]==len(candidates)
    metrics={}
    for arm, group in roots.items():
        assert len(set.union(*group.values())) == sum(map(len,group.values()))
        group["FN"]=targets-group["TP"]
        metrics[arm]={k:len(v) for k,v in group.items()}
        m=metrics[arm]
        m.update(precision=m["TP"]/(m["TP"]+m["FP"]),recall=m["TP"]/len(targets))
    hist=read(EXP/"142-receiver-taint-output-budget/finding-rescore-r237.json")["versions"]["142"]
    return dict(registry_version=spec["registry_version"],routes=route_counts,statuses=statuses,metrics=metrics,
                roots={a:{k:sorted(v) for k,v in g.items()} for a,g in roots.items()},
                paired={kind:delta(roots["old"][kind],roots["new"][kind]) for kind in ("TP","Other_TP","Extra","FP")},
                valid_pairs=sum(all(a["status"]=="valid" for a in o["arms"].values())
                                for o in measured.values() if o["route"]=="taint"),
                valid_pairs_only={k:delta(both_valid["old"][k],both_valid["new"][k]) for k in both_valid["old"]},
                historical={kind:delta(set(hist[field]),roots["new"][kind]) for kind,field in
                            (("TP","target_hits"),("FP","false_positives"),("Other_TP","other_hits"))})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args=cli.parse_args()
    results=score()
    path=HERE/"results.json"
    if args.write:
        freeze(path,results)
    assert results==read(path)
    print(json.dumps(results["metrics"],ensure_ascii=False))
