"""Replay A2 on the pre-expansion registry-235 packets, including real truncations."""
import argparse
from collections import Counter
from pathlib import Path
import json
import runpy
from tempfile import TemporaryDirectory

from pairs import digest, exp, read, review, wire


def compare(repo, packet_dir):
    archive = exp(repo, "129") / "online-v1"
    first = exp(repo, "118")
    pins = read(archive / "manifest.json")
    old_pins = read(first / "manifest.json")["artifacts_sha256"]
    for rel in ("../cohort.json", "../../118-source-authorization-screening/manifest.json"):
        assert digest((archive / rel).read_bytes()) == pins["reference_sha256"][rel]
    assert digest((first / "decider.py").read_bytes()) == old_pins["decider.py"]
    request_for = runpy.run_path(str(first / "decider.py"))["request"]
    assert digest((archive / "decisions.json").read_bytes()) == pins["artifacts_sha256"]["decisions.json"]
    cohort = {r["task_id"]: r for r in read(archive.parent / "cohort.json")}
    previous = {r["task_id"]: r for r in read(archive / "decisions.json")}
    labels = {r["id"]: r for r in read(exp(repo, "128") / "routing.json")}
    newer = read(exp(repo, "256") / "outcomes.json")
    assert cohort.keys() == previous.keys() == {p.stem for p in packet_dir.glob("*.json")}
    assert len(cohort) == 87
    findings = []
    totals = Counter()
    with TemporaryDirectory() as tmp:
        cache = Path(tmp)
        for key, spec in sorted(cohort.items()):
            raw = (packet_dir / (key + ".json")).read_bytes()
            assert digest(raw) == spec["packet_sha256"]
            task = json.loads(raw)
            request = request_for(task, review.load("decider-118.json"))
            body = wire(request, pretty=True)
            original = previous[key]
            assert digest(body) == spec["request_sha256"] == original["request_sha256"]
            if original["source"] == "118":
                path = first / "decider-receipts" / f"{key}.json"
                receipt_pin = old_pins[f"decider-receipts/{key}.json"]
            else:
                path = archive / "receipts" / f"{key}.json"
                receipt_pin = pins["artifacts_sha256"][f"receipts/{key}.json"]
            assert digest(path.read_bytes()) == receipt_pin
            review.import_receipt(cache, body, read(path))
            item = {"task": task, "decision": request["state"]}
            status, trail, _ = review.review("A2", item, cache, live=False, replay_frozen=True)
            assert trail[0]["choice"] == original["choice"] and trail[0]["source"] == "cache"
            expected = ("filtered_decider", ["decider"]) if original["route"] == "defer" else ("missing_receipt", ["decider", "taint"])
            assert (status, [step["stage"] for step in trail]) == expected
            status, trail, _ = review.review("A2", item, cache, live=False)
            if original["packet_complete"]:
                assert (status, [step["stage"] for step in trail]) == expected
                totals["complete_" + original["route"]] += 1
                continue
            assert status == "incomplete_task_context" and [s["stage"] for s in trail] == ["evidence"]
            info = labels[key]
            rebuilt = read(exp(repo, "256") / "packets" / f"{key}.json")
            assert rebuilt["id"] == key and all(rebuilt["coverage"][f] is False for f in ("incomplete", "truncated"))
            totals["held_before_decider"] += 1
            findings.append({"task": key, "project": info["project_id"], "receiver": info["receiver"],
                             "entry": info["signature"], "historical_choice": original["choice"],
                             "reason": trail[0]["reason"], "route_in_256": newer[key]["route"]})
    return {"registry_version": 235, "packets": len(cohort), "counts": dict(totals),
            "after_rebuilding_on_registry_252": dict(Counter(f["route_in_256"] for f in findings)),
            "incomplete_inputs": findings}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repository", type=Path)
    ap.add_argument("packets", type=Path, help="review directory emitted by experiment 128 rebuild.cjs")
    args = ap.parse_args()
    print(json.dumps(compare(args.repository.resolve(), args.packets), indent=2, ensure_ascii=False))
