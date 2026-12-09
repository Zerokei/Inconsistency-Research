"""Materialize a project snapshot from the individually verified deployment builds in 284."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "284-scanner-audit-scope"
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner import deployment_scope, project_scope
from scanner.source import canonical, digest, load_audit_scope, read_project


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def inventory():
    manifest = read(HERE / "manifest.json")
    index = OLD / "deployments/index.json"
    scope = OLD / "scope-lock.json"
    assert digest(index.read_bytes()) == manifest["deployment_index_sha256"]
    assert digest(scope.read_bytes()) == manifest["scope_lock_sha256"]
    snapshots = {}
    for key in ("registry", "pending"):
        data = gzip.decompress((ROOT / manifest[key + "_snapshot"]).read_bytes())
        assert digest(data) == manifest[key + "_sha256"]
        for row in json.loads(data)["cases"]:
            case = row["directory"].removeprefix("datasets/")
            snapshots[case] = (row["project"], row.get("audit") or case)
    archive = read(index)
    overrides = manifest["scope_overrides"]
    assert set(overrides).issubset({job["id"] for job in archive["jobs"]})
    project_audits = defaultdict(set)
    for job in archive["jobs"]:
        case, = job["cases"]
        project, audit = snapshots[case]
        project_audits[project].add(audit)
    locked = read(scope)["jobs"]
    groups = defaultdict(lambda: defaultdict(list))
    for job in archive["jobs"]:
        case, = job["cases"]
        project, audit = snapshots[case]
        pin = locked["deployments/" + job["id"]]
        assert pin["cases"] == [case] and pin["basis"] == job["basis"]
        # Independent networks and alternative versions of the same implementation
        # have separate contexts within their project. Membership never creates a runtime edge.
        default = "project" if len(project_audits[project]) == 1 else "snapshot-" + digest(audit.encode())[:12]
        override = overrides.get(job["id"], {})
        scenario = override.get("scenario", default)
        role = override.get("role", "production")
        groups[project][scenario].append({**job, "role": role, "pin": pin["input_sha256"],
                                          "known_project_gap": case in archive["gaps"]})
    return groups


def original(job):
    pin = read(OLD / "runs/deployments" / job["id"] / job["pin"] / "pin.json")
    assert digest(canonical(pin)) == job["pin"]
    paths = {key: (OLD / job[key]).resolve(strict=True) for key in ("project", "scope", "build", "solc")}
    for key in ("scope", "build", "solc"):
        assert digest(paths[key].read_bytes()) == pin["inputs"][key]
    _, files, settings, config_hash = read_project(paths["project"], paths["build"], load_audit_scope(paths["scope"]))
    assert [{k: f[k] for k in ("role", "path", "sha256")} for f in files] == pin["sources"]
    assert config_hash == pin["config_sha256"] and settings == pin["compiler_settings"]
    compiler = re.search(r'\.load\("(\d+\.\d+\.\d+)"\)', paths["solc"].read_text())[1]
    return paths, pin, compiler


def effective(job, workspace, name):
    paths, pin, compiler = original(job)
    stage = workspace / name
    stage.mkdir()
    options = SimpleNamespace(project=paths["project"], audit_scope=paths["scope"],
                              config=paths["build"], solc_js=paths["solc"])
    try:
        deployment_scope.prepare(options, stage)
    except ValueError as exc:
        if not (stage / "provenance.json").is_file() and str(exc).startswith(
                ("部署范围编译失败", "创建声明与依赖段边界不一致", "同一行含多个目标角色")):
            save(stage / "provenance.json", {"input_sha256": pin["config_sha256"], "errors": [str(exc)]})
        if not (stage / "provenance.json").is_file() or not read(stage / "provenance.json")["errors"]:
            raise
    closure = read(stage / "provenance.json")
    scope, config = paths["scope"], paths["build"]
    if not closure["errors"]:
        scope, config = stage / "scope.txt", stage / "build.json"
    _, files, _, config_hash = read_project(paths["project"], config, load_audit_scope(scope))
    hashes = {f["path"]: f["sha256"] for f in files}
    assert hashes == {f["path"]: f["sha256"] for f in pin["sources"]}
    record = dict(id=name, root=str(paths["project"]), scope=str(scope), config=str(config),
                  config_sha256=config_hash, compiler=compiler, sources=hashes, role=job["role"])
    provenance = dict(build=name, deployment=job["id"], input_sha256=job["pin"], role=job["role"],
                      verified_deployment_scope="complete" if job["complete"] else "partial",
                      constructor_scope="original_only" if closure["errors"] else "checked",
                      constructor_evidence_sha256=digest(canonical(closure)))
    if closure["errors"]:
        provenance["diagnostics"] = closure["errors"]
    return record, provenance


def export(project, scenario, jobs, destination):
    with TemporaryDirectory() as temp:
        stage = Path(temp)
        records, evidence = [], []
        for i, job in enumerate(sorted(jobs, key=lambda j: j["id"]), 1):
            record, proof = effective(job, stage, f"b{i:02d}")
            records.append(record)
            evidence.append(proof)
        # No case label, GT identifier, review text or historical address is passed to a detector.
        spec = stage / "input.json"
        save(spec, {"schema": "scanner-project-scope/v1", "project": "snapshot", "builds": records})
        result = project_scope.prepare(spec, destination)
    summary = dict(project=project, scenario=scenario, cases=sorted({c for j in jobs for c in j["cases"]}),
                   known_project_gap=any(j["known_project_gap"] for j in jobs),
                   members=evidence, scope_sha256=result["scope_sha256"],
                   production=result["production"], dependencies=len(result["dependencies"]),
                   qualified_paths=result["qualified_paths"], analysis_profiles=result["analysis_profiles"],
                   provenance_sha256=digest(canonical(result)))
    return summary


def validate(work):
    project, scenario, jobs = work
    with TemporaryDirectory() as temp:
        return export(project, scenario, jobs, Path(temp) / "audit")


def scan(project, scenario, jobs, destination, detectors=None, instance_state=None):
    destination.mkdir(parents=True, exist_ok=False)
    bundle = destination / "input"
    summary = export(project, scenario, jobs, bundle)
    save(destination / "deployment-origins.json", summary)
    by_id = {j["id"]: j for j in jobs}
    compilers = {}
    for member in summary["members"]:
        paths, _, version = original(by_id[member["deployment"]])
        if version in compilers and digest(compilers[version].read_bytes()) != digest(paths["solc"].read_bytes()):
            raise ValueError(f"solc {version} 的原始加载配置存在冲突")
        compilers[version] = paths["solc"]
    reports = []
    for i, profile in enumerate(summary["analysis_profiles"], 1):
        output = destination / f"profile-{i}"
        args = [sys.executable, "-m", "scanner", "scan", bundle / "project",
                "--audit-scope", bundle / "scope.txt", "--config", bundle / profile["config"],
                "--solc-js", compilers[profile["compiler"]], "--static-only", "--output", output]
        for version, compiler in sorted(compilers.items()):
            if version != profile["compiler"]:
                args.extend(["--fallback-solc-js", compiler])
        if detectors:
            args.extend(["--detectors", detectors])
        if instance_state:
            args.extend(["--instance-state", Path(instance_state).resolve(strict=True)])
        proc = subprocess.run(args, cwd=ROOT / "Scanner", text=True, capture_output=True, check=False)
        if proc.returncode not in (0, 2) or not (output / "report.json").is_file():
            raise RuntimeError(proc.stderr or proc.stdout)
        report = read(output / "report.json")
        assert report["run_config"]["source_selection"]["sha256"] == summary["scope_sha256"]
        assert report["run_config"]["mode"] == "static_only"
        reports.append(report)
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="列出项目、独立场景与部署构建数")
    for action, help_text in (("export", "生成 Scanner 共用的审计范围"), ("scan", "按项目场景执行离线静态扫描")):
        one = sub.add_parser(action, help=help_text)
        one.add_argument("project")
        one.add_argument("--scenario", default="project")
        one.add_argument("--output", type=Path, required=True)
        if action == "scan":
            one.add_argument("--detectors", help="默认运行全部 Detector")
            one.add_argument("--instance-state", type=Path, help="该项目场景的实例配置")
    all_cases = sub.add_parser("check", help="离线重建全部部署输入并比对冻结结果")
    all_cases.add_argument("--workers", type=int, default=4)
    all_cases.add_argument("--output", type=Path, help="将新结果写入尚不存在的文件")
    args = parser.parse_args()
    groups = inventory()
    work = [(project, scenario, jobs) for project, scenarios in sorted(groups.items())
            for scenario, jobs in sorted(scenarios.items())]
    if args.action == "list":
        for project, scenario, jobs in work:
            print(project, scenario, len(jobs), sep="\t")
    elif args.action in {"export", "scan"}:
        if args.project not in groups or args.scenario not in groups[args.project]:
            parser.error("未登记的项目或场景，可用 list 查看")
        jobs = groups[args.project][args.scenario]
        if args.action == "scan":
            reports = scan(args.project, args.scenario, jobs, args.output, args.detectors, args.instance_state)
            for i, report in enumerate(reports, 1):
                print(f"profile-{i}", report["compiler"], {k: v["status"] for k, v in report["detectors"].items()})
            if any(d["status"] == "incomplete" for report in reports for d in report["detectors"].values()):
                sys.exit(2)
        else:
            record = export(args.project, args.scenario, jobs, args.output)
            save(args.output / "deployment-origins.json", record)
            print(f"{len(record['members'])} 个构建，{len(record['production'])} 份生产源码。{args.output}")
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            rows = list(pool.map(validate, work))
        if args.output:
            save(args.output, rows)
        elif rows != read(HERE / "scopes.json"):
            sys.exit("生成的审计范围与冻结记录不符")
        print(len(groups), "个项目条目，", len(rows), "个场景")
