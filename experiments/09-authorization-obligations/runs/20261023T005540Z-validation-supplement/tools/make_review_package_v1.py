"""Make an immutable arm-redacted review copy of explicit terminal reports."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]


def load(path):
    return json.loads(path.read_text())


def sha(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def save(path, value):
    with path.open("x") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=Path, required=True, help="JSON array of explicit request IDs")
    parser.add_argument("--prefix", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.prefix)
    selected = load(args.requests)
    assert isinstance(selected, list) and len(selected) == len(set(selected))
    freeze_path = RUN / "protocol/study.freeze.v1.json"
    freeze = load(freeze_path)
    requests = {q["request_id"]: q for q in freeze["final_requests"]}
    assert set(selected) <= requests.keys()
    sources = {s["input_id"]: s for c in freeze["cases"] for s in c["sources"].values() if s}
    reports, candidates, identities, report_map, artifacts = [], [], [], [], []
    for rid in selected:
        q = requests[rid]
        request = load(ROOT / q["request_path"])
        folder = RUN / "results/raw" / rid
        meta_path = folder / "metadata.json"
        metadata = load(meta_path)
        assert metadata["status"] in {"ok", "failed", "insufficient_input", "refused"}, "Report is not terminal"
        assert metadata["request_sha256"] == q["request_sha256"]
        parsed_path = folder / "parsed.json"
        parsed = load(parsed_path) if parsed_path.exists() else {}
        report_id = "report-" + sha(rid)[:12]
        reports.append({"report_id": report_id, "input_id": q["input_id"], "runtime_status": metadata["status"],
                        "status": parsed.get("status"), "scope_summary": parsed.get("scope_summary"),
                        "uncertainties": parsed.get("uncertainties", []), "coverage_limits": parsed.get("coverage_limits", []),
                        "source_path": request["input_path"], "origin_manifest": sources[q["input_id"]]["origin_manifest"]})
        report_map.append({"report_id": report_id, "request_id": rid, "input_id": q["input_id"],
                           "arm": q["arm"], "split": q["split"], "targets": q["targets"]})
        artifacts.append({"report_id": report_id, "metadata_sha256": sha(meta_path.read_bytes()),
                          "parsed_sha256": sha(parsed_path.read_bytes()) if parsed_path.exists() else None})
        for finding in parsed.get("findings", []):
            cid = "candidate-" + sha(rid + "|" + finding["id"])[:12]
            body = {k: v for k, v in finding.items() if k != "id"}
            body["root_cause"] = re.sub(r"^\s*B[1-7]\s*(?:[—–:\-]|\([^)]*\)\s*[:\-])\s*", "", body["root_cause"])
            candidates.append({"candidate_id": cid, "report_id": report_id, "input_id": q["input_id"], "finding": body})
            identities.append({"candidate_id": cid, "report_id": report_id, "request_id": rid,
                               "finding_id": finding["id"], "input_id": q["input_id"], "arm": q["arm"], "split": q["split"]})
    package = {"created_at": datetime.now(timezone.utc).isoformat(), "source_freeze_sha256": sha(freeze_path.read_bytes()),
               "method": "Arm/request IDs omitted from review copies. Source provenance and wording may reveal history or arm; retrospective assistant review, not fully blind or human adjudication.",
               "requirements": "Every candidate source-first T/F/U with actual source hashes/lines, policy, trace, preconditions/counterevidence and within-request root groups. Save first review before private maps/GT. New non-GT truths and critical differences require independent second review or remain unresolved. Failures and target-level abstentions stay unknown.",
               "reports": sorted(reports, key=lambda x: x["report_id"]),
               "candidates": sorted(candidates, key=lambda x: x["candidate_id"]), "artifact_hashes": artifacts}
    base = RUN / "evaluation/review-packages"
    save(base / (args.prefix + ".candidates.json"), package)
    save(base / (args.prefix + ".private-map.json"), identities)
    save(base / (args.prefix + ".report-private-map.json"), report_map)
    print(json.dumps({"prefix": args.prefix, "reports": len(reports), "candidates": len(candidates)}))


if __name__ == "__main__":
    main()
