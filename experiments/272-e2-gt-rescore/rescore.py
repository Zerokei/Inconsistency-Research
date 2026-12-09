"""按新登记的 E2 finding 复核既有报警。默认逐字节校验，--write 重建本实验产物。"""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def identity_hash(ids):
    return sha256(json.dumps(sorted(ids), ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def project(manifest):
    for path, digest in manifest["inputs"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    registry_bytes = gzip.decompress((HERE / "registry.json.gz").read_bytes())
    assert sha256(registry_bytes).hexdigest() == manifest["registry_sha256"]
    registry = json.loads(registry_bytes)
    version = registry["registry_version"]
    assert version == manifest["registry_version"]
    cases = {c["case_id"]: c for c in registry["cases"] if c["status"] == "classified"}
    original = ROOT / "experiments/271-pending-precision"
    score = read(original / "results-v2.json")
    scanner = read(original / score["arms"]["scanner"]["ledger"])
    scanner_baseline = read(ROOT / "experiments/270-comparison-precision/scanner.json")
    hits = {i for detector in scanner_baseline["detectors"] for i in detector["known_hit_ids"]}
    assert identity_hash(hits) == score["arms"]["scanner"]["gt_ids_sha256"]
    actaint = read(ROOT / manifest["baseline_scores"]["actaint"])
    trace = {k: read(ROOT / path) for k, path in manifest["baseline_scores"].items() if k.startswith("trace-")}
    report_index = {c["case_id"]: c for c in read(ROOT / manifest["actaint_index"])["cases"]}
    assert set(cases) == {r["case"] for r in actaint["reviews"]}
    assert all(set(cases) == {c["case"] for c in arm["cases"]} for arm in trace.values())
    first_run = ROOT / manifest["admissions"][0]["run"]
    original_registry = (first_run / "before/datasets/manifest.json").read_bytes()
    assert sha256(original_registry).hexdigest() == read(first_run / "plan.json")["parent"]["manifest_sha256"]
    baseline = json.loads(original_registry)
    assert baseline["registry_version"] == score["registry_version"]
    old_cases = {c["case_id"]: c for c in baseline["cases"] if c["status"] == "classified"}
    assert old_cases.keys() == cases.keys()
    for case, row in cases.items():
        assert row["source_files"] == old_cases[case]["source_files"], case
    releases = read(ROOT / "experiments/251-order-corpus/results.json")["reviews"]
    discoveries = {}
    for admission in manifest["admissions"]:
        run = ROOT / admission["run"]
        plan = read(run / "plan.json")
        case = plan["case_id"]
        finding, = plan["added_finding_ids"]
        root = case + "/" + finding
        assert next(r for r in registry["reference_extension_runs"] if r["run"] == admission["run"])["added_finding_ids"] == [finding]
        reference = read(run / "reference.json")
        reference_item, = [f for f in reference["findings"] if f["id"] == finding]
        assert reference_item["review"]["status"] == "human_reviewed"
        source, = reference_item["source_scope"]["files"]
        assert any(s["path"] == cases[case]["directory"] + "/" + source["path"] and s["sha256"] == source["sha256"] for s in cases[case]["source_files"])
        review, = [row for row in scanner["reviewed"] if row["id"] == admission["review"]]
        assert review["disposition"] == "extra_confirmed" and root not in hits
        member, = review["members"]
        alarm = releases[member["alarm"].split("#")[1]]
        assert alarm["verdict"] == "confirmed" and alarm["receipt"] == member["receipt"]
        assert sha256((ROOT / member["receipt"]).read_bytes()).hexdigest() == alarm["receipt_sha256"]
        assert plan["prior_evidence"][member["receipt"]] == alarm["receipt_sha256"]
        evidence = f'{reference_item["description"]} · E2 冻结回执 {alarm["root"]}。'
        discoveries[root] = dict(detector=member["detector"], entry=member["entry"], reason=evidence)
        hits.add(root)
        entry, = [e for e in score["detector_reviews"][member["detector"]]["entries"] if e["entry"] == member["entry"]]
        summary, = [r for r in score["review_summary"] if r["claim"] == review["claim"] and r["arms"] == ["scanner"]]
        for item in (entry, summary):
            assert item["status"] == "extra_confirmed"
            item.update(status="registered_tp", root=root, reason=evidence)
        review.update(disposition="registered_tp", root=root, reason=evidence)
        assert report_index[case]["report_block_count"] == 0
        actaint["reviews"].append(dict(root=root, case=case, finding=finding, status="miss", blocks=[],
            reason="本案例的 ACTaint 原始报告块为 0，未报告此授权缺口。", new_gt=True,
            description_sha256=sha256(reference_item["description"].encode()).hexdigest()))
        for arm in trace.values():
            row, = [c for c in arm["cases"] if c["case"] == case]
            assert row["warnings"] == 0 and row["coverage"] in {"partial", "complete"}
            row["findings"].append(dict(id=finding, root=root, entry_hit=False, root_hit=False, evidence=[], coverage=row["coverage"]))
            arm["roots"].append(dict(root=root, hit=False, entry_hit=False, any_complete_case=row["coverage"] == "complete"))

    score.update(experiment=272, registry_version=version, gt_roots=score["gt_roots"]+len(discoveries), discoveries=discoveries)
    actaint.update(registry_version=version, finding_count=len(actaint["reviews"]), root_count=score["gt_roots"])
    assert actaint["finding_count"] == registry["evaluation_references"]["findings"]
    outputs = {"actaint.json": actaint, "scanner.json": scanner}
    for key, arm in trace.items():
        arm["registry_version"] = version
        outputs[key+".json"] = arm
    for key, arm in score["arms"].items():
        path = (original / arm["ledger"]).resolve()
        assert sha256(path.read_bytes()).hexdigest() == arm["ledger_sha256"]
        arm["ledger"] = str(Path("..") / path.relative_to(HERE.parent))
        if key == "scanner":
            scanner.update(parent=str(path.relative_to(ROOT)), parent_sha256=arm["ledger_sha256"])
            for item in scanner["reviewed"]:
                item["review"] = str(Path("..") / original.name / item["review"])
            arm.update(tp=len(hits), precision=[len(hits), len(hits)+arm["fp_unique"]], gt_ids_sha256=identity_hash(hits),
                       ledger="scanner.json", ledger_sha256=sha256(encode(scanner)).hexdigest())
    outputs["results.json"] = score
    return outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, result in project(read(HERE / "manifest.json")).items():
        if args.write:
            (HERE / name).write_bytes(encode(result))
        else:
            assert (HERE / name).read_bytes() == encode(result), name
    print("两项准入、五组冻结回执投影和独立误报计数核对通过。")
