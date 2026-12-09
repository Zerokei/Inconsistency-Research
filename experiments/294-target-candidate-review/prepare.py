"""Freeze the existing Scanner candidates and keep evaluation anchors outside the model inputs."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EX = HERE.parent
BASE = EX / "284-scanner-audit-scope"
R289 = EX / "289-target-static-recovery"
R291 = EX / "291-project-audit-scope"
R292 = EX / "292-preaudit-miss-triage"
R293 = EX / "293-foundry-project-inputs"
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner.source import canonical, digest
from scanner.review import atomic, model_settings, TAINT_MAX_OUTPUT_TOKENS


def read(file):
    return json.loads(file.read_bytes())


def save(file, obj):
    atomic(file, (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode())


def packet(key):
    raw = gzip.decompress((HERE / "packets" / (key + ".json.gz")).read_bytes())
    if digest(raw) != key:
        raise ValueError("候选包指纹不符")
    return json.loads(raw)


def run(output):
    if os.environ.get("PYTHONHASHSEED") != "0":
        raise ValueError("须使用 PYTHONHASHSEED=0 重建 Scanner 输入")
    if (output / "manifest.json").exists():
        raise ValueError("目标已有冻结清单，请用 --output 指定新目录")
    previous = read(R289 / "audit.json")["roots"]
    aligned = read(EX / "285-target-gt-alignment/alignment.json")
    manifest293 = read(R293 / "manifest.json")
    snapshot = ROOT / manifest293["registry_snapshot"]
    assert digest(gzip.decompress(snapshot.read_bytes())) == manifest293["registry_sha256"]
    added = {"8", "13", "166", "168", "vader-h14/AC-LP-COLLATERAL-CONSENT-01"}
    roots = {k: dict(target=v["target"], project=aligned[k]["project"], development=aligned[k]["development_hits"],
                     candidate_in_284=any(build["before"] for build in v["builds"].values()), packets=[])
             for k, v in previous.items() if k in added or any(build["current"] for build in v["builds"].values())}
    assert len(roots) == 23 and sum(r["candidate_in_284"] for r in roots.values()) == 6
    groups = defaultdict(list)
    for gt, root in roots.items():
        label = next(iter(previous[gt]["builds"]))
        key = label if label.startswith("formal-c4-") else root["project"]
        groups[key].append(gt)
    dep = runpy.run_path(str(R292 / "dependencies.py"))
    projects = runpy.run_path(str(R291 / "projects.py"))
    c4 = runpy.run_path(str(EX / "286-scanner-static-inputs/retest.py"))
    foundry = runpy.run_path(str(R293 / "retest.py"))
    dep_archive = R292 / "dependency-sources.json.gz"
    assert digest(dep_archive.read_bytes()) == dep["M"]["dependency_sources_sha256"]
    overlays = json.loads(gzip.decompress(dep_archive.read_bytes()))
    c4_jobs = {j["id"]: j for j in read(BASE / "formal-c4/index.json")["jobs"]}
    deployments = projects["inventory"]()

    def static(entry):
        key, members = entry
        families = sorted({d for gt in members for d in roots[gt]["target"]["detectors"]})
        joined = ",".join(families)
        project = key.removeprefix("formal-c4-")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            origin = {}
            if key in deployments:
                jobs = deployments[key]["project"]
                reports = projects["scan"](key, "project", jobs, folder / "joint", joined)
                origin = read(folder / "joint/deployment-origins.json")
                expected, = [s for s in read(R291 / "scopes.json") if s["project"] == key and s["scenario"] == "project"]
                assert origin == expected
            elif project in overlays:
                spec = dep["M"]["projects"][project]
                package = spec["packages"][0]
                extra = overlays[project][package]
                reports = [dep["run"](project, dict(spec, detectors=joined), extra, folder)]
                origin = dict(package=package, overlay={k: digest(v.encode()) for k, v in sorted(extra.items())},
                              original_sources_sha256=spec["sources_sha256"])
            elif key == manifest293["project_id"]:
                bundle = foundry["registered_input"](key)
                for name, sha in manifest293["bundle_sha256"].items():
                    foundry["checked"](bundle / name, sha)
                foundry["export"](bundle, folder / "input")
                args = [sys.executable, "-m", "scanner", "scan", folder / "input/project", "--config",
                        folder / "input/build.json", "--audit-scope", folder / "input/scope.txt", "--solc-js",
                        foundry["SOLC"], "--detectors", joined, "--static-only", "--output", folder / "scan"]
                proc = subprocess.run(args, cwd=ROOT / "Scanner", capture_output=True, text=True)
                if proc.returncode not in (0, 2):
                    raise RuntimeError(proc.stderr)
                reports = [read(folder / "scan/report.json")]
                assert digest(canonical(reports[0]["sources"])) == read(R293 / "results.json")["arms"]["restored"]["sources_sha256"]
                origin = dict(bundle=manifest293["bundle"], audit_pin=manifest293["audit_pin"])
            else:
                job = c4_jobs[key]
                archived = BASE / job["evidence"]
                files = json.loads(gzip.decompress((archived.parent / "sources.json.gz").read_bytes()))
                for path, code in files.items():
                    dest = folder / "input" / path
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(code.encode())
                _, report, _ = c4["run_job"](folder, "formal-c4", dict(job, project=str(folder / "input")), families)
                reports = [report]
                origin = dict(archive=str(archived.parent.relative_to(ROOT)), sources_sha256=digest((archived.parent / "sources.json.gz").read_bytes()))
            profiles, content, mapping = [], {}, defaultdict(list)
            for number, report in enumerate(reports, 1):
                assert report["implementation_sha256"] == manifest293["scanner_sha256"] and report["version"] == manifest293["scanner"]
                assert report["run_config"]["mode"] == "static_only"
                matched = []
                for family, stage in report["detectors"].items():
                    for item in stage["items"]:
                        for gt in members:
                            target = roots[gt]["target"]
                            if (family not in target["detectors"] or item["contract"] != target["host"]
                                    or item["entry"].split("(")[0] not in target["entries"]):
                                continue
                            # Scanner embeds the task as JSON text. Preserve its field order for byte-identical review.
                            raw = json.dumps({"detector": family, "item": item}, ensure_ascii=False,
                                             separators=(",", ":")).encode()
                            identifier = digest(raw)
                            content[identifier] = raw
                            mapping[gt].append(identifier)
                            matched.append(identifier)
                profiles.append(dict(profile=number, compiler=report["compiler"], config_sha256=report["config_sha256"],
                                     sources=report["sources"], scope_sha256=report["run_config"]["source_selection"]["sha256"],
                                     counts={k: len(v["items"]) for k, v in report["detectors"].items()}, matched=sorted(set(matched))))
            return key, dict(origin=origin, profiles=profiles), content, mapping

    builds, packets = {}, {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for key, build, content, mapping in pool.map(static, groups.items()):
            builds[key] = build
            packets.update(content)
            for gt, ids in mapping.items():
                roots[gt]["packets"] = sorted(set(ids))
            print(key, len(content), flush=True)
    if any(not r["packets"] for r in roots.values()):
        raise RuntimeError("当前项目输入缺少静态候选 " + str([gt for gt, r in roots.items() if not r["packets"]]))
    for key, raw in packets.items():
        atomic(output / "packets" / (key + ".json.gz"), gzip.compress(raw, mtime=0))
    save(output / "cohort.json", roots)
    save(output / "projects.json", builds)
    sources = [R289 / "audit.json", EX / "285-target-gt-alignment/alignment.json", R291 / "scopes.json",
               R292 / "manifest.json", dep_archive, R293 / "manifest.json", R293 / "results.json"]
    pins = {str(f.relative_to(ROOT)): digest(f.read_bytes()) for f in sources}
    for name in ("cohort.json", "projects.json"):
        pins[str((HERE / name).relative_to(ROOT))] = digest((output / name).read_bytes())
    families = sorted({d for v in roots.values() for d in v["target"]["detectors"]})
    n_decider = sum("decision" in (item := json.loads(raw)["item"]) and
                    (json.loads(raw)["detector"] == "A2" or item.get("route") != "taint") for raw in packets.values())
    save(output / "manifest.json", dict(experiment=294, registry_version=405, registry_snapshot=manifest293["registry_snapshot"],
         registry_sha256=manifest293["registry_sha256"], scanner_version=manifest293["scanner"],
         scanner_sha256=manifest293["scanner_sha256"], selection="289 对应入口已生成的 18 个根因，加上 291、292、293 各自恢复的 1、3、1 项。每项目运行历史命中家族，保留全部匹配候选和构建配置。",
         scoring="仅正常放行并获 confirmed 且权限缺失、主体和受保护效果符合登记根因者计入。一根因仅计一次。",
         models=model_settings(families, False), max_output_tokens=TAINT_MAX_OUTPUT_TOKENS,
         limits=dict(decider=n_decider, taint=len(packets)), roots=len(roots), projects=len(builds), packets=len(packets),
         sha256=pins))
    save(output / "checkpoint.json", dict(stage="static_candidates_frozen", roots=len(roots), packets=len(packets)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE, help="静态重建须指定尚无冻结清单的目录")
    run(parser.parse_args().output.resolve())
