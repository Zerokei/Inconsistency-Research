"""Score a routing run against frozen candidate identities, packets and known targets."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "116-cross-contract-source-authorization"


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data)


def key(row):
    entry = row["entry"]
    return row["receiver"], row["signature"], entry["path"], entry["start"], entry["end"]


def compare(run):
    cfg = read(BASE / "manifest.json")
    for name in ("build-summary.json.gz", "structural-results.json"):
        if hashlib.sha256((BASE / name).read_bytes()).hexdigest() != cfg["artifacts_sha256"][name]:
            raise ValueError(f"Baseline changed: {name}")
    baseline = {p["project_id"]: p for p in read(BASE / "build-summary.json.gz")["projects"]}
    if run["registry_version"] != cfg["registry_version"]:
        raise ValueError("Different dataset versions")
    projects = {}
    retained = set()
    reasons = Counter()
    locals_deferred = ambiguous = overlap = 0
    all_chars = review_chars = 0
    for project in run["projects"]:
        name = project["project_id"]
        if name in projects:
            raise ValueError(f"Duplicate project {name}")
        routes = {key(row):row for row in project["routes"]}
        old = {key(task):task for task in baseline[name]["tasks"]}
        if (routes.keys() != old.keys() or len(routes) != len(project["routes"])
                or len(old) != len(baseline[name]["tasks"])):
            raise ValueError(f"Changed candidate population in {name}")
        selected = {}
        for identity, row in routes.items():
            if row["lane"] not in {"review","defer"}:
                raise ValueError("Unrecognized lane")
            task = old[identity]
            chars = task["coverage"]["evidenceChars"]
            all_chars += chars
            if row["lane"] == "review":
                selected[task["id"]] = task["packet_sha256"]
                review_chars += chars
            else:
                reasons[row["reason"]] += 1
            local = row["lane"] == "defer" and row["reason"] != "receiver_binding_needed"
            locals_deferred += local
            ambiguous += row["ambiguous"]
            overlap += local and row["ambiguous"]
        if (selected != {t["id"]:t["sha256"] for t in project["tasks"]}
                or len(selected) != len(project["tasks"])):
            raise ValueError(f"Missing, extra, duplicate or changed review packet in {name}")
        retained.update(selected)
        projects[name] = dict(before=len(old), review=len(selected), deferred=len(old)-len(selected))
    if projects.keys() != baseline.keys():
        raise ValueError("Incomplete project population")
    targets = {}
    for gt in read(BASE / "structural-results.json")["findings"]:
        targets[str(gt["mechanism_id"])] = any(t["task_id"] in retained and t["evidence_delivered"]
                                               for t in gt["matched_tasks"])
    return dict(projects=projects, before=sum(p["before"] for p in projects.values()), review=len(retained),
                deferred=sum(reasons.values()), reasons=dict(reasons), local_only_rule_total=locals_deferred,
                ambiguity_only_rule_total=ambiguous, rules_overlap=overlap, retained_targets=targets,
                source_chars_before=all_chars, source_chars_review=review_chars,
                semantic_results="not_measured")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("routing", type=Path)
    print(json.dumps(compare(read(parser.parse_args().routing)), ensure_ascii=False, indent=2))
