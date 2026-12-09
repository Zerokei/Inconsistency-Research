"""Rebuild the three packets offline, verify ordered receipts and rescore the adjudications."""
import argparse
import json
import sys

from run import HERE, EXP, ROOT, baseline, bind, build, digest, encode, freeze, read

sys.path.insert(0, str(EXP / "245-uncovered-economic-authorization"))
from scanner_baseline import published_matrix


def verify():
    manifest = read(HERE / "manifest.json")
    for filename, pin in manifest["implementation_sha256"].items():
        bind(digest((HERE / filename).read_bytes()) == pin, "implementation identity " + filename)
    notes = read(HERE / "adjudications.json")
    order = manifest["order"]
    bind(order == ["35", "168", "11"] and set(order) == set(notes), "full ordered target set")
    previous = 0
    scores = []
    for target in manifest["targets"]:
        i = target["id"]
        row = read(HERE / i / "entry.json")
        wire, pin = build(i)
        bind(row == pin and wire == (HERE / i / "request.json").read_bytes(), "source-to-request rebuild")
        if i == "35":
            revised_wire, _ = build(i, revised=True)
            bind(wire == revised_wire, "revised selector preserves BGeoToken request")
        receipt, = (HERE / i / "receipts").glob("*-taint.json")
        attempt, = read(receipt)["attempts"]
        bind(attempt["state"] == "received" and attempt["http_status"] == 200, "single successful attempt")
        bind(previous < attempt["started_at"] <= attempt["finished_at"], "sequential case dispatch")
        previous = attempt["finished_at"]
        packet = json.loads(json.loads(wire)["input"])
        baseline.HERE = HERE / i
        result = baseline.inspect({i: wire}, {i: packet})[i]
        note = notes[i]
        bind(result["status"] == "valid" and result["answer"]["verdict"] == "confirmed", "valid confirmation")
        bind(note["classification"] == "TP" and note["same_root_reason"] and
             result["receipt_sha256"] == note["receipt_sha256"], "adjudicated receipt")
        gt = target["findings"][0]
        ref = ROOT / note["reference"]
        bind(note["case"] == row["case"] == gt["case"] and note["finding"] == row["finding"] == gt["finding"]
             and digest(ref.read_bytes()) == note["reference_sha256"], "GT reference identity")
        finding, = [f for f in read(ref)["findings"] if f["id"] == gt["finding"]]
        bind(digest(finding["description"].encode()) == gt["description_sha256"], "frozen GT root")
        bind(digest(encode(packet)) == row["packet_sha256"], "packet identity")
        scores.append(dict(root=i, entry=row["entry"], source=row["source_sha256"], documents=row["documents"],
                           verdict=result["answer"]["verdict"], cited=result["answer"]["source_lines"],
                           classification=note["classification"], receipt_sha256=result["receipt_sha256"]))
    bind([s["root"] for s in scores] == order, "case order")
    matrix = published_matrix()
    bind(matrix["registry"] == manifest["registry_version"], "matrix registry")
    covered = {str(r["id"]) for r in matrix["rows"] if r["hits"]}
    remaining = {str(r["id"]) for r in matrix["rows"] if not r["hits"]}
    bind(set(order) <= remaining and len(covered) == 127 and len(matrix["rows"]) == 171, "published baseline")
    return dict(registry_version=matrix["registry"], outcomes=scores,
                covered_targets=len(scores), distinct_requests=len(scores), published=len(covered),
                projected=len(covered | set(order)), denominator=len(matrix["rows"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze-results", action="store_true")
    args = cli.parse_args()
    results = verify()
    if args.freeze_results:
        freeze(HERE / "results.json", encode(results))
    bind(results == read(HERE / "results.json"), "stored results")
    print(json.dumps(results, ensure_ascii=False))
