"""Validate frozen request identities, recover historical decisions and count adjudicated roots."""
from collections import Counter
import argparse
import gzip
import json
import sys
from compare import HERE, EXP, ROOT, CONFIG, PROMPT, read, sha, encode, frozen


def historical(row):
    details = row["new"]
    if "identical_receipt" in row:
        path = ROOT/row["identical_receipt"]
        wire_sha = details["request"]
        if "247-economic-credit-targets" in path.parts:
            base = path.parents[1]
            wire = (base/"request.json").read_bytes()
            root = int(base.name)
            note = read(base.parent/"adjudications.json")[base.name]
            assert sha(path.read_bytes()) == note["receipt_sha256"]
        else:
            base = EXP/"238-economic-taint-budget-replay"
            task, = [k for k,v in read(base/"manifest.json")["requests"].items() if v["request_sha256"] == wire_sha]
            packet = read(EXP/"234-economic-taint-regression/inputs.json")[task]
            wire = frozen.taint_budget.prepare_request(frozen.baseline.original_body(packet,PROMPT,CONFIG,20000))
            note = read(base/"adjudications.json")[task]
            root = note["gt"]
        assert sha(wire) == wire_sha and sha((ROOT/note["reference"]).read_bytes()) == note["reference_sha256"]
        frozen.baseline.HERE = path.parents[1]
        packet = json.loads(json.loads(wire)["input"])
        verdict = frozen.baseline.inspect({"entry":wire},{"entry":packet})["entry"]
        assert verdict["status"] == "valid" and verdict["answer"]["verdict"] == "confirmed" and note["classification"] == "TP"
        return dict(group="exact_archive",verdict="confirmed",classification="TP",root=root,
                    receipt=str(path.relative_to(ROOT)),receipt_sha256=sha(path.read_bytes()))
    if "historical_budget_receipt" in row:
        path = ROOT/row["historical_budget_receipt"]
        cohort = path.parents[1]
        task = path.stem
        packet = read(cohort/"inputs.json")[task]
        wire = frozen.baseline.original_body(packet,PROMPT,CONFIG,CONFIG["max_output_tokens"])
        assert read(path)["request_sha256"] == sha(wire) == details["historical_budget_request"]
        assert sha(frozen.taint_budget.prepare_request(wire)) == details["request"]
        original, = [v for v in read(cohort/"results.json")["primary"] if v["task"] == task and v["family"] == "credit"]
        assert original["state"] == "valid" and original["receipt_sha256"] == sha(path.read_bytes())
        if original["classification"]:
            note = read(cohort/"adjudications.json")[task]
            assert sha((ROOT/note["reference"]).read_bytes()) == note["reference_sha256"] and note["gt"] == original["gt"]
        return dict(group="historical_budget",verdict=original["verdict"],classification=original["classification"],
                    root=original["gt"],receipt=str(path.relative_to(ROOT)),receipt_sha256=original["receipt_sha256"])


def results():
    config = read(HERE/"manifest.json")
    batch = read(HERE/"comparison.json")
    counts = Counter(r["comparison"] for r in batch["entries"])
    assert len(batch["units"]) == 162 and sum(u["old"]["candidates"] for u in batch["units"]) == 510
    assert sum(u["new"]["candidates"] for u in batch["units"]) == 513 and counts["added"] == 3
    notes = read(HERE/"adjudications.json") if (HERE/"adjudications.json").exists() else {}
    q = batch["queue"]
    assert set(q) == {r["new"]["request"] for r in batch["entries"] if r["comparison"] in
                       {"added","changed","restored"} and r["new"].get("request") and "identical_receipt" not in r}
    decisions, confirmed = [],set()
    for row in batch["entries"]:
        h = row.get("new",{}).get("request")
        if not h:
            continue
        item = historical(row)
        if h in q:
            assert not item
            wire = gzip.decompress((HERE/q[h]).read_bytes())
            frozen.taint_budget.check_request(wire,h)
            packet = json.loads(json.loads(wire)["input"])
            path = HERE/"receipts"/(h+"-taint.json")
            item = dict(group="differential",status="awaiting_receipt")
            if path.exists():
                j = read(path)
                assert len(j["attempts"]) == 1 and j["request_sha256"] == h
                turn, = j["attempts"]
                item.update(status=turn["state"],receipt=str(path.relative_to(ROOT)),receipt_sha256=sha(path.read_bytes()))
                if turn["state"] == "received":
                    frozen.baseline.HERE = HERE
                    outcome = frozen.baseline.inspect({h:wire},{h:packet})[h]
                    item["status"] = outcome["status"]
                    if outcome["status"] == "valid":
                        item["verdict"] = outcome["answer"]["verdict"]
                    if item.get("verdict") == "confirmed":
                        confirmed.add(h)
                        if h in notes:
                            note = notes[h]
                            assert note["host"] == row["host"] and note["entry"] == row["entry"]
                            assert note["claim"] == outcome["answer"]["effect"] and note["cited_lines"] == outcome["answer"]["source_lines"]
                            assert note["classification"] in {"TP","Other_TP","FP"}
                            item.update(classification=note["classification"],root=note.get("root"),fp_group=note.get("fp_group"))
                            assert note["receipt_sha256"] == item["receipt_sha256"] and note["reason"]
                            assert note["sources"] and all(sha((ROOT/p).read_bytes()) == digest for p,digest in note["sources"].items())
                        else:
                            item["classification"] = "pending"
        if item:
            decisions.append(dict(request=h,host=row["host"],entry=row["entry"],**item))
    assert set(notes) <= confirmed
    targets = set(config["targets"])
    hit = {r["root"] for r in decisions if r.get("classification") == "TP"}
    other = {r["root"] for r in decisions if r.get("classification") == "Other_TP" and r.get("root") is not None}
    fps = {r["fp_group"] for r in decisions if r.get("classification") == "FP"}
    assert hit <= targets and None not in fps
    sys.path.insert(0,str(EXP/"245-uncovered-economic-authorization"))
    from scanner_baseline import published_matrix
    raw = gzip.decompress((ROOT/config["registry"]).read_bytes())
    assert sha(raw) == config["registry_sha256"]
    matrix = published_matrix()
    assert matrix["registry"] == json.loads(raw)["registry_version"]
    published = {str(r["id"]) for r in matrix["rows"] if r["hits"]}
    assert len(published) == 127 and len(matrix["rows"]) == 171
    fresh = [r for r in decisions if r["group"] == "differential"]
    fresh_gt = {r["root"] for r in fresh if r.get("classification") in {"TP","Other_TP"} and r.get("root") is not None}
    previous_gt = {r["root"] for r in decisions if r["group"] != "differential" and r.get("classification") == "TP"}
    return dict(registry_version=247,static=dict(counts),requests=len(q),
                family_targets=sorted(targets),covered=sorted(hit),other_gt=sorted(other),
                missed=sorted(targets-hit),newly_covered_vs_archive=sorted(fresh_gt-previous_gt),
                differential_verdicts=dict(Counter(r.get("verdict","no_verdict") for r in fresh)),
                review_groups=dict(Counter(r["group"] for r in decisions)),
                fp_groups=sorted(fps),pending=sum(r.get("classification") == "pending" for r in decisions),
                audited_family_precision=[len(hit),len(hit)+len(fps)],prespecified_recall=[len(hit),len(targets)],
                published=len(published),scanner_projection=[len(published|set(map(str,hit|other))),len(matrix["rows"])],
                valid_reviews=sum("verdict" in r for r in decisions),verdicts=dict(Counter(r.get("verdict","no_verdict") for r in decisions)),
                reviews=decisions)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=["status","freeze","verify"])
    mode = cli.parse_args().mode
    data = results()
    if mode == "freeze":
        assert all(r["status"] == "valid" for r in data["reviews"] if r["group"] == "differential")
        assert data["review_groups"]["differential"] == data["requests"] and not data["pending"]
        frozen.freeze(HERE/"results.json",encode(data))
    if mode == "verify":
        assert data == read(HERE/"results.json")
    print(json.dumps({k:v for k,v in data.items() if k!="reviews"},ensure_ascii=False))
