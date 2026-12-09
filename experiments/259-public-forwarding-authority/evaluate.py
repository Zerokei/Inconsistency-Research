"""Read saved responses, verify cited locations, and apply independent root adjudications."""
import argparse
from collections import Counter
import json

from run import BASE, HERE, check_request, cohort, digest, encoded, freeze, pinned, prepared, request

DIRECT = {18, 23, 36, 101, 173}


def read_reports(revision):
    current, _ = prepared()
    packets, _ = cohort()
    folder = HERE / "r1" if revision == "r1" else HERE
    manifest = json.loads((folder / "manifest.json").read_bytes())
    entries = json.loads(pinned(folder / "static.json", manifest["static_sha256"]))
    if revision == "r1":
        import tarfile
        pinned(HERE / "static-r1.tar.gz", current["original_archive_sha256"])
        with tarfile.open(HERE / "static-r1.tar.gz") as archive:
            assert archive.extractfile("manifest.json").read() == (folder / "manifest.json").read_bytes()
            for name, expected in manifest["code_sha256"].items():
                assert digest(archive.extractfile(name).read()) == expected
    records = {}
    for key, entry in entries.items():
        row = {"stage": entry["decision"], "verdict": None}
        records[key] = row
        if entry["decision"] == "exclude":
            continue
        expected = manifest["requests"][key]
        check_request(request(packets[key]), expected)
        path = HERE / "receipts" / f"{expected}-taint.json"
        if not path.is_file():
            row["stage"] = "missing"
            continue
        journal = json.loads(path.read_bytes())
        assert journal["request_sha256"] == expected
        attempt = journal["attempts"][-1]
        if attempt["state"] != "received":
            row["stage"] = attempt["state"]
            continue
        response = json.loads(attempt["raw_response"])
        row.update(stage=response["status"], receipt_sha256=digest(path.read_bytes()))
        if row["stage"] != "completed":
            row["details"] = response.get("incomplete_details")
            continue
        messages = [c["text"] for item in response["output"] if item["type"] == "message"
                    for c in item["content"] if c["type"] == "output_text"]
        if len(messages) != 1:
            row["stage"] = "no_structured_answer"
            continue
        try:
            answer = json.loads(messages[0])
        except ValueError:
            row["stage"] = "invalid_output"
            continue
        if answer.get("verdict") not in {"refuted", "confirmed", "unresolved"}:
            row["stage"] = "invalid_output"
            continue
        locations = {(doc["file"], int(line.split()[0])) for doc in packets[key]["documents"] for line in doc["lines"]}
        citations = []
        for effect in answer["effects"]:
            refs = [(r["file"], r["line"]) for r in effect["references"]]
            citations.append({"provided": len(refs), "valid": sum(r in locations for r in refs),
                              "unknown": [r for r in refs if r not in locations]})
        row.update(verdict=answer["verdict"], citations=citations, answer=answer)
    return records


def score(records):
    labels = json.loads((HERE / "adjudications.json").read_bytes())
    targets = json.loads((BASE / "manifest.json").read_bytes())["evaluation_only"]["reference_entries"]
    alerts = {k for k, row in records.items() if row["verdict"] == "confirmed"}
    assert alerts == set(labels["alerts"]) & {k for k,r in records.items() if r["stage"] != "exclude"}
    roots = {cat: set() for cat in ["TP", "Other_TP", "FP", "pending"]}
    target_hits = set()
    for key, decisions in labels["alerts"].items():
        row = records[key]
        if row["stage"] == "exclude":
            continue
        assert len(decisions) == len(row["answer"]["effects"]) and decisions
        for evidence, decision in zip(row["citations"], decisions):
            cat, identity = decision["class"], decision["identity"]
            assert decision["reason"] and identity
            if cat == "not_asserted":
                continue
            if cat == "TP":
                assert evidence["valid"]
                if int(identity) in DIRECT and key in targets[identity]:
                    target_hits.add(int(identity))
            roots[cat].add(identity)
    tp, fp = len(roots["TP"]), len(roots["FP"])
    return {
        "stages": dict(Counter(r["stage"] for r in records.values())),
        "verdicts": dict(Counter(r["verdict"] for r in records.values() if r["verdict"])),
        "confirmed_entries": len(alerts),
        "root_classes": {k: sorted(v) for k, v in roots.items()},
        "hits": sorted(target_hits), "misses": sorted(DIRECT - target_hits),
        "target_recall": [len(target_hits), len(DIRECT)],
        "adjudicated_target_family_precision": [tp, tp + fp],
        "separate_effects": labels["separate_effects"],
        "entries": {k: {a: v for a, v in r.items() if a != "answer"} for k, r in records.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect", "freeze", "verify"])
    parser.add_argument("--revision", choices=["r1", "r2"], default="r2")
    args = parser.parse_args()
    records = read_reports(args.revision)
    if args.action == "inspect":
        print(json.dumps(records, ensure_ascii=False, indent=2))
    else:
        result = score(records)
        path = HERE / ("r1/scores.json" if args.revision == "r1" else "scores.json")
        if args.action == "freeze":
            freeze(path, encoded(result))
        else:
            assert path.read_bytes() == encoded(result)
        print(json.dumps({k: v for k, v in result.items() if k != "entries"}, ensure_ascii=False, indent=2))
