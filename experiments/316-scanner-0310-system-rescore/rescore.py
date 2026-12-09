"""Recompute 0.3.10 project-level scores from verified, frozen alert identities."""

import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RULES = Path("Scanner/scanner")
SCANNER_SUFFIXES = {".py", ".cjs", ".json", ".txt"}


def read(path):
    data = (ROOT / path).read_bytes()
    return json.loads(gzip.decompress(data) if str(path).endswith(".gz") else data)


def digest(data):
    return sha256(data).hexdigest()


def score_ratio(number, total):
    return [number, total] if total else None


def implementation_hash(files):
    entries = {str(Path(name).relative_to(RULES)): checksum for name, checksum in files.items()
               if Path(name).is_relative_to(RULES)}
    return digest(json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def verify_scanner(plan, baseline, retest):
    with ZipFile(ROOT / plan["baseline_implementation"]) as archive:
        old = {name: digest(archive.read(name)) for name in archive.namelist() if not name.endswith("/")}
    snapshot = subprocess.check_output(
        ["git", "archive", "--format=zip", plan["scanner_commit"], "Scanner"], cwd=ROOT)
    with ZipFile(BytesIO(snapshot)) as archive:
        files = {name: digest(archive.read(name)) for name in archive.namelist() if not name.endswith("/")
                 and (name in old or Path(name).is_relative_to(RULES) and Path(name).suffix in SCANNER_SUFFIXES)}
        catalog = json.loads(archive.read("Scanner/scanner/catalog.json"))
    changed = {name: {"before": old.get(name), "after": files.get(name)} for name in sorted(old.keys() | files.keys())
               if old.get(name) != files.get(name)}
    assert implementation_hash(old) == baseline["implementation_sha256"]
    assert implementation_hash(files) == retest["scanner_sha256"] == plan["implementation_sha256"]
    assert changed == plan["reviewed_implementation_delta"]
    return catalog


def retained_alerts(directory, projects, evidence_lock):
    retained = set()
    profiles = 0
    for project in projects:
        path = Path(directory) / "runs" / (project + ".json.gz")
        assert digest((ROOT / path).read_bytes()) == evidence_lock[path.as_posix()], path
        for profile in read(path):
            profiles += 1
            for item in profile["items"]:
                if alert := item.get("alert"):
                    assert alert == item["previous_alert"], (project, alert)
                    retained.add((project, alert))
    return retained, profiles


def project_scores(plan, baseline, paper):
    base_projects = baseline["projects"]
    projections = {}
    previous_groups = baseline["claim_groups"]
    target = {key for key, row in paper["roots"].items() if "business-config-address" in row["detector_targets"]}
    for source in plan["b3_retests"]:
        directory = Path(source)
        final = read(directory / "results.json")
        retained, profiles = retained_alerts(directory, base_projects, read(directory / "evaluation-lock.json"))
        assert profiles == final["profiles"] == 100 and len(base_projects) == final["projects"] == 91

        def project(ledger):
            return {key: kept for key, locations in ledger.items()
                    if (kept := [loc for loc in locations if loc[2] != "B3" or tuple(loc[:2]) in retained])}

        def b3_groups(ledger):
            return {key for key, locations in ledger.items() if any(loc[2] == "B3" for loc in locations)}

        hits = project(baseline["hits"])
        outside_hits = project(baseline["outside_cohort_hits"])
        claims = {kind: project(ledger) for kind, ledger in previous_groups.items()}
        assert b3_groups(hits) & target == set(final["target_tp"]["after"])
        assert b3_groups(hits) - target == set(final["other_tp"]["after"])
        assert b3_groups(outside_hits) == set(final["outside_cohort"]["after"])
        for kind, ledger in claims.items():
            assert b3_groups(ledger) == set(final[kind]["after"]), kind
        version = read(directory / "manifest.json")["scanner"]
        projections[version] = {"tp": len(hits), "fp": len(claims["fp_groups"]),
                                "pending": len(claims["pending"]), "b3_fp": len(b3_groups(claims["fp_groups"]))}

    assert version == plan["scanner"]
    assert hits.keys() == baseline["hits"].keys()
    return dict(scanner=version, cohort=plan["cohort"], registry_version=plan["registry_version"],
                projects=base_projects, profiles=profiles, roots=baseline["roots"],
                tp=len(hits), fp=len(claims["fp_groups"]), pending=len(claims["pending"]),
                recall=score_ratio(len(hits), baseline["roots"]),
                adjudicated_precision=score_ratio(len(hits), len(hits) + len(claims["fp_groups"])),
                without_confirmed_hit=baseline["without_confirmed_hit"], hits=hits, outside_cohort_hits=outside_hits,
                claim_groups=claims, comparison=projections,
                removed_fp_groups=sorted(previous_groups["fp_groups"].keys() - claims["fp_groups"].keys()))


def table_scores(paper, project, catalog, plan):
    detectors = {row["id"]: row for row in catalog}
    assert len(detectors) == len(catalog) == len(paper["detectors"]) == 11
    assert set(paper["detectors"]) == {row["key"] for row in catalog}
    roots = {}
    for key, row in paper["roots"].items():
        confirmed = {loc[2] for loc in project["hits"].get(key, [])}
        hits = {}
        for detector in sorted(confirmed):
            family = detectors[detector]["key"]
            if family in row["detector_targets"]:
                state = "target"
            elif row["detector_hits"].get(family) == "discovery":
                state = "discovery"
            else:
                state = "other"
            hits[family] = state
        tools = [name for name in row["hit_by"] if name != "scanner"]
        roots[key] = {"hit_by": (["scanner"] if hits else []) + tools,
                      "detector_targets": row["detector_targets"], "detector_hits": hits}

    tables = {}
    for detector, row in detectors.items():
        key = row["key"]
        count = sum(key in root["detector_targets"] for root in roots.values())
        target, discovery, other = (sum(v["detector_hits"].get(key) == status for v in roots.values())
                                    for status in ("target", "discovery", "other"))
        fp, pending = (sum(any(loc[2] == detector for loc in locations) for locations in project["claim_groups"][kind].values())
                       for kind in ("fp_groups", "pending"))
        tables[key] = {"title": detector + " " + row["title"], "version": row["version"], "targets": count,
                       "target_tp": target, "discovery_tp": discovery, "other_tp": other,
                       "fp": fp, "pending": pending, "fn": count - target,
                       "precision": score_ratio(target + discovery, target + discovery + fp),
                       "recall": score_ratio(target, count)}
    scanner = {"title": "Scanner " + project["scanner"], "tp": project["tp"], "fp": project["fp"],
               "fn": len(project["without_confirmed_hit"]), "precision": project["adjudicated_precision"],
               "recall": project["recall"], "pending": project["pending"]}
    return {"registry_version": plan["registry_version"], "cohort": plan["cohort"], "count": project["roots"],
            "project_evaluation": {"scanner": project["scanner"], "projects": len(project["projects"]),
                                   "profiles": project["profiles"], "pending": project["pending"]},
            "tools": {**paper["tools"], "scanner": scanner}, "detectors": tables, "roots": roots}


def main(write):
    plan = read(HERE / "manifest.json")
    for path, expected in plan["inputs"].items():
        assert digest((ROOT / path).read_bytes()) == expected, path
    base_manifest = read(plan["baseline_manifest"])
    baseline = read(plan["baseline_results"])
    paper = read(plan["paper_results"])
    cohort = read(plan["cohort"])
    assert cohort["registry_version"] == plan["registry_version"] == base_manifest["registry_version"]
    assert cohort["registry_sha256"] == plan["registry_sha256"] == base_manifest["registry_sha256"]
    registry = gzip.decompress((ROOT / base_manifest["registry_snapshot"]).read_bytes())
    assert digest(registry) == plan["registry_sha256"] and json.loads(registry)["registry_version"] == plan["registry_version"]
    assert cohort["cohort_revision"] == plan["cohort_revision"] and baseline["roots"] == len(cohort["included"])
    assert paper["roots"].keys() == cohort["included"].keys() and baseline["cohort"] == paper["cohort"] == plan["cohort"]
    assert set(baseline["without_confirmed_hit"]) == cohort["included"].keys() - baseline["hits"].keys()
    catalog = verify_scanner(plan, base_manifest, read(Path(plan["b3_retests"][-1]) / "manifest.json"))
    project = project_scores(plan, baseline, paper)
    scores = table_scores(paper, project, catalog, plan)
    for name, data in (("project-results.json", project), ("results.json", scores)):
        output = HERE / name
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if write:
            output.write_text(payload, encoding="utf-8")
        else:
            assert output.read_text(encoding="utf-8") == payload, name
    print(json.dumps(scores["tools"]["scanner"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="重建本实验的结果文件")
    main(parser.parse_args().write)
