"""Recompute the cohort audit and the source controls; compare to the frozen artifacts."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from panel import HERE, ROOT, run as replay


FAMILIES = {"C1", "C2", "E1", "E2", "E3"}
FIT = {"direct": "直接", "partial": "部分", "outside": "范围外", "unverified": "未核实"}
BOUNDARY = {
    "none": "—", "state_history": "状态历史或生命周期", "role_config": "角色或配置写权限",
    "entry_context": "跨入口或阶段", "identity": "有效身份来源", "object_scope": "对象或作用域",
    "external": "外部实现语义", "amount": "数量与出资差额", "other_effect": "其他受保护效果",
}


def read(path):
    return json.loads(path.read_bytes())


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def key(root):
    return (0, int(root)) if root.isdecimal() else (1, root)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def full_review(manifest):
    cfile = ROOT / manifest["cohort"]
    require(sha(cfile.read_bytes()) == manifest["cohort_sha256"], "Cohort fingerprint mismatch")
    cohort = read(cfile)
    raw = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    require(sha(raw) == cohort["registry_sha256"] == manifest["registry_sha256"], "Registry fingerprint mismatch")
    registry = json.loads(raw)
    require(registry["registry_version"] == cohort["registry_version"] == manifest["registry_version"], "Registry mismatch")
    included = cohort["included"]
    finding_ids = {f for v in included.values() for f in v["findings"]}
    require(len(finding_ids) == sum(len(v["findings"]) for v in included.values()), "Finding counted twice")
    case_ids = {f.split("/", 1)[0] for f in finding_ids}
    locks, sources, findings = {}, {}, {}
    for case in registry["cases"]:
        case_id = case["case_id"]
        if case_id not in case_ids:
            continue
        base = f"datasets/test_cases/{case_id}"
        ref = f"{base}/description/assets/evaluation-reference.json"
        raw_ref = (ROOT / ref).read_bytes()
        reference = json.loads(raw_ref)
        canonical = json.dumps(reference, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        require(sha(canonical) == case["evaluation_reference"]["sha256"], ref)
        require(any(a["path"] == ref and a["sha256"] == sha(raw_ref) for a in case["assets"]), ref)
        findings[case_id] = {f["id"] for f in reference["findings"]}
        files = {}
        for unit in case["source_files"]:
            name = unit["path"]
            require(name.startswith(base + "/buggy/"), name)
            data = (ROOT / name).read_bytes()
            files[name] = sha(data)
            require(files[name] == unit["sha256"], name)
            sources[name] = data.decode().splitlines()
        locks[case_id] = {"evaluation_reference": ref, "evaluation_sha256": sha(raw_ref), "sources": files}
    require(set(locks) == case_ids, "Missing registered case")
    require(all(f.split("/", 1)[1] in findings[f.split("/", 1)[0]] for f in finding_ids), "Finding identity mismatch")

    rows = {}
    ordered = sorted(included, key=key)
    for index, batch in enumerate(("low", "mid", "high")):
        seq = read(HERE / "review" / f"{batch}.json")
        require([r["root"] for r in seq] == ordered[index * 41:(index + 1) * 41], batch)
        rows.update({r["root"]: r for r in seq})
    for k, change in read(HERE / "review/adjudication.json").items():
        require(rows[k]["fit"] == change["original"], f"Unexpected first reading of {k}")
        rows[k].update({field: v for field, v in change.items() if field != "original"})
    require(set(rows) == set(included), "Missing or extraneous GT")
    for k, row in rows.items():
        require(row["fit"] in FIT and row["boundary"] in BOUNDARY, k)
        require((row["boundary"] == "none") == (row["fit"] == "direct"), k)
        require((row["family"] in FAMILIES) == (row["fit"] in ("direct", "partial")), k)
        require(row["decision"] and row["why"] and row["anchors"], k)
        allowed = {f.split("/", 1)[0] for f in included[k]["findings"]}
        for a in row["anchors"]:
            name, n = a["path"], a["line"]
            require(name in sources and name.split("/")[2] in allowed, f"{k}: {name}")
            require(0 < n <= len(sources[name]) and sources[name][n - 1].strip(), f"{k}: {name} {n}")
    return included, rows, locks


def groups_for(included, manifest):
    old = read(ROOT / manifest["development_reference"])["development_cases"]
    development = {v["root"] for v in old.values()}
    dev_jobs = {v["job"] for v in old.values()}
    by_case = defaultdict(set)
    for job, metadata in read(ROOT / manifest["audit_scenarios"]).items():
        for case in metadata["cases"]:
            if case.startswith("test_cases/"):
                by_case[case.split("/", 1)[1]].add(job)
    jobs = {k: set.union(*(by_case[f.split("/", 1)[0]] for f in v["findings"])) for k, v in included.items()}
    require(all(jobs.values()), "Unmapped audit scenario")
    prior = read(ROOT / manifest["historical_targets"])
    targets = {k: sorted(FAMILIES & set(prior.get(k, {}).get("target_detectors", []))) for k in included}
    five = {k for k, t in targets.items() if t}
    all_roots = set(included)
    groups = {"all": all_roots, "development": development, "additional": all_roots - development,
              "different_audit_scenario": {k for k, js in jobs.items() if js.isdisjoint(dev_jobs)},
              "historical_five_targets": five, "additional_five_targets": five - development,
              "other_historical_targets_or_unassigned": all_roots - five}
    return groups, jobs, targets


def count(roots, rows):
    counter = Counter(rows[k]["fit"] for k in roots)
    return {"roots": len(roots), **{tag: counter[tag] for tag in FIT}}


def root_label(root):
    return "#" + root if root.isdecimal() else root.split("/", 1)[1]


def matrix(included, rows, targets):
    out = ["# 123 个独立根因的角色图复核", "",
           "本表以独立根因为单位。项目名旁的登记链接保留所有 finding 别名。"
           "“此前目标”来自实验 285。分类理由为本轮看过 GT 后的复核，源码链接指向实际采用的代码。"
           "口径见[协议](PROTOCOL.md)，汇总与源码对照见[报告](REPORT.md)。", "",
           "| 根因及项目 | 此前目标 | 本轮归类 | 受保护的决定与判断依据 | 源码 |",
           "|---|---|---|---|---|"]
    for k in sorted(included, key=key):
        r = rows[k]
        v = included[k]
        labels = []
        for f in v["findings"]:
            case, fid = f.split("/", 1)
            labels.append(f"[{fid}](../../datasets/test_cases/{case}/description/assets/evaluation-reference.json)")
        classification = FIT[r["fit"]] + (" " + r["family"] if r["family"] else "")
        if r["boundary"] != "none":
            classification += " · " + BOUNDARY[r["boundary"]]
        by_file = defaultdict(list)
        for a in r["anchors"]:
            by_file[a["path"]].append(a["line"])
        links = " · ".join(f"{Path(p).name} " + ", ".join(f"[{n}](../../{p}#L{n})" for n in nums)
                           for p, nums in by_file.items())
        title = f"{root_label(k)} {v['project']}<br>" + " · ".join(labels)
        why = r["decision"].rstrip("。？") + "。 " + r["why"]
        cells = (title, " / ".join(targets[k]) or "—", classification, why, links)
        out.append("| " + " | ".join(s.replace("|", "\\|") for s in cells) + " |")
    return "\n".join(out) + "\n"


def artifacts(manifest):
    included, rows, locks = full_review(manifest)
    groups, jobs, targets = groups_for(included, manifest)
    panel = replay()
    reference = read(HERE / "panel-reference.json")
    require(set(panel) == set(reference), "Panel identity mismatch")
    matches = [k for k, v in reference.items() if panel[k]["verdict"] == v["expected"]]
    tested = {v["root"] for v in reference.values() if v["root"] is not None}
    require(tested <= groups["different_audit_scenario"], "Panel overlaps development scenes")
    require(all(v["expected"] == "risk" and rows[v["root"]]["fit"] == "direct"
                for v in reference.values() if v["root"] is not None), "Panel reference mismatch")
    panel_builds = read(HERE / "panel-inputs.json")["builds"]
    # Bind the paired ShadowFi reference to the registry's verified revision.
    fixed = panel_builds["shadow.second"]["sources"][0]
    registry = json.loads(gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes()))
    shadow = next(c for c in registry["cases"] if c["case_id"] == fixed["source_path"].split("/")[2])
    require(shadow["fixed_version_status"] == "verified" and any(s["path"] == fixed["source_path"] and
            s["sha256"] == fixed["sha256"] for s in shadow["fixed_source_files"]), "Fixed provenance")
    summary = {
        "registry_version": manifest["registry_version"],
        "cases": len(locks), "finding_ids": sum(len(v["findings"]) for v in included.values()),
        "audit_scenarios": len(set.union(*jobs.values())),
        "additional_audit_scenarios": len(set.union(*(jobs[k] for k in groups["different_audit_scenario"]))),
        "registered_sources": sum(len(v["sources"]) for v in locks.values()),
        "cited_sources": len({a["path"] for r in rows.values() for a in r["anchors"]}),
        "source_anchors": sum(len(r["anchors"]) for r in rows.values()),
        "groups": {name: count(keys, rows) for name, keys in groups.items()},
        "direct_by_family": dict(sorted(Counter(r["family"] for r in rows.values() if r["fit"] == "direct").items())),
        "boundaries": {b: count({k for k in rows if rows[k]["boundary"] == b}, rows) for b in BOUNDARY if b != "none"},
        "panel": {"builds": len(panel_builds), "paths": len(panel), "expected_matches": len(matches),
                  "mismatches": sorted(set(panel) - set(matches)), "gt_roots": sorted(tested, key=key),
                  "verdicts": dict(sorted(Counter(v["verdict"] for v in panel.values()).items()))},
    }
    return {"source-lock.json": dump(locks), "results.json": dump(summary),
            "MATRIX.md": matrix(included, rows, targets), "panel-results.json": dump(panel)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write derived tables and results for this experiment")
    args = parser.parse_args()
    manifest = read(HERE / "manifest.json")
    version = subprocess.check_output(["z3", "--version"], text=True).strip()
    require(version == manifest["solver"], version)
    for path, digest in manifest["input_sha256"].items():
        require(sha((ROOT / path).read_bytes()) == digest, f"Changed protocol or evidence: {path}")
    for name, value in artifacts(manifest).items():
        path = HERE / name
        if args.write:
            path.write_bytes(value.encode())
        else:
            require(path.read_bytes() == value.encode(), f"Changed result: {name}")
    summary = read(HERE / "results.json")
    frozen = ("manifest.json", "REPORT.md", "MATRIX.md", "source-lock.json", "results.json", "panel-results.json")
    checkpoint = {"experiment": 312, "stage": "completed", "reviewed": summary["groups"]["all"]["roots"],
                  "compiled_builds": summary["panel"]["builds"], "evaluated_paths": summary["panel"]["paths"],
                  "sha256": {name: sha((HERE / name).read_bytes()) for name in frozen}}
    path = HERE / "checkpoint.json"
    if args.write:
        path.write_text(dump(checkpoint))
    else:
        require(read(path) == checkpoint, "Checkpoint mismatch")
    print("已核对 123 项根因、登记源码和选定路径的二值判定。")


if __name__ == "__main__":
    main()
