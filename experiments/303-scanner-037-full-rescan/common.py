"""Fixed inputs and paths for the Scanner 0.3.7 closed-corpus evaluation."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
PRODUCT = ROOT / "Scanner"
OLD = EX / "283-scanner-r405-evaluation"
BASE = EX / "284-scanner-audit-scope"
DEP = EX / "291-project-audit-scope"
OVERLAY = EX / "292-preaudit-miss-triage"
R302 = EX / "302-downstream-context-retest"
INDEX = ROOT / "datasets/scanner_inputs/r405/projects/index.json"
sys.path.insert(0, str(PRODUCT))
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from scanner.review import atomic, model_settings, TAINT_MAX_OUTPUT_TOKENS
from scanner.source import canonical, digest


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def save(path, obj):
    raw = (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    atomic(path, gzip.compress(raw, compresslevel=4, mtime=0) if path.suffix == ".gz" else raw)


def file_hash(path):
    return digest(path.read_bytes())


def rel(path):
    return str(path.relative_to(ROOT))


def verify_scanner():
    package = PRODUCT / "scanner"
    hashes = {p.relative_to(package).as_posix(): file_hash(p) for p in package.rglob("*")
              if p.is_file() and p.suffix in {".py", ".cjs", ".json", ".txt"}}
    if digest(canonical(hashes)) != read(R302 / "manifest.json")["scanner_sha256"]:
        raise ValueError("运行代码与冻结的 Scanner 0.3.7 不一致")


def manifest():
    return read(HERE / "manifest.json")


def freeze():
    verify_scanner()
    current = read(ROOT / "datasets/cohorts/current.json")
    cohort = ROOT / current["cohort"]
    assert file_hash(cohort) == current["cohort_sha256"]
    snapshot = EX / "301-overgrant-evaluation-r412/registry-r412.json.gz"
    raw = gzip.decompress(snapshot.read_bytes())
    assert raw == (ROOT / "datasets/manifest.json").read_bytes()
    assert digest(raw) == read(cohort)["registry_sha256"]
    old = read(OLD / "evaluation-roots.json")
    pending = ROOT / "datasets/pending_review/manifest.json"
    pending_tags = {c["directory"].removeprefix("datasets/") for c in read(pending)["cases"]}
    roots, selected = {}, set()
    for key, info in read(cohort)["included"].items():
        cases = sorted({"test_cases/" + f.rsplit("/", 1)[0] for f in info["findings"]})
        roots[key] = dict(scope="paper", findings=info["findings"], cases=cases)
        selected.update(cases)
    for key, info in old["roots"].items():
        if info["cohort"] != "pending_review":
            continue
        assert key not in roots and info["scope"] in {"window", "old_window"}
        cases = sorted({"pending_review/" + f.rsplit("/", 1)[0] for f in info["findings"]})
        assert set(cases) <= pending_tags
        selected.update(cases)
        roots[key] = dict(scope=info["scope"], findings=info["findings"], cases=cases)
    assert len(roots) == 154 + 147 + 1 and len(selected) == 108 + 147

    index = read(INDEX)
    registered = set(index["projects"])
    # These are project-scoped, source-pinned scenario files. Each is shared by all twelve detectors.
    states = {k: v for k,v in (
        ("formal-c4-pooltogether-august", "pooltogether-draw-h2/description/assets/audit-fixtures/direct-integration-r1.json"),
        ("formal-c4-vader-2021-04-production-v2", "vader-h14/description/assets/audit-fixtures/lending-project-r1.json"),
        ("formal-c4-yield", "yield-m7/description/assets/audit-fixtures/pool-project-r1.json"))}
    jobs = {}
    for group in ("formal-c4", "pending-c4"):
        for item in read(BASE / group / "index.json")["jobs"]:
            cases = sorted(selected.intersection(item["cases"]))
            if not cases:
                continue
            key = item["id"]
            job = dict(group=group, cases=cases, scope_complete=item["complete"], basis=item["basis"],
                       kind="registered" if key in registered else "contest", project=key)
            if key in states:
                job["instance_state"] = "datasets/test_cases/" + states[key]
            jobs[key] = job
    for group in read(DEP / "scopes.json"):
        cases = sorted(selected.intersection(group["cases"]))
        if not cases:
            continue
        project, scenario = group["project"], group["scenario"]
        key = "deployment-" + digest(canonical([project,scenario]))[:16]
        name = index["aliases"].get(project)
        assert not name or scenario == "project"
        jobs[key] = dict(group="deployments", cases=cases, project=project, scenario=scenario,
                         kind="registered" if name else "joint", registered=name,
                         scope_complete=not group["known_project_gap"] and all(m["verified_deployment_scope"]=="complete" for m in group["members"]),
                         basis=rel(DEP / "scopes.json"), members=[m["deployment"] for m in group["members"]])
    assert set.union(*(set(j["cases"]) for j in jobs.values())) == selected
    assert all(j["cases"] for j in jobs.values())
    save(HERE / "roots.json", roots)
    save(HERE / "projects.json", jobs)
    sources = [snapshot, cohort, pending, INDEX, OLD / "evaluation-roots.json", BASE / "scope-lock.json",
               DEP / "manifest.json", DEP / "scopes.json", OVERLAY / "manifest.json", OVERLAY / "dependency-sources.json.gz",
               R302 / "scanner-0.3.7.zip", R302 / "manifest.json", HERE / "projects.json", HERE / "roots.json",
               *[BASE / g / "index.json" for g in ("formal-c4","pending-c4","deployments")]]
    for j in jobs.values():
        if state := j.get("instance_state"):
            statefile = ROOT / state
            sources.extend([statefile, *(statefile.parent / e["path"] for e in read(statefile)["evidence"].values())])
    detectors = [r["id"] for r in read(PRODUCT / "scanner/catalog.json")]
    meta = dict(experiment=303, scanner="0.3.7", implementation=read(R302 / "manifest.json")["scanner_sha256"],
                registry_version=412, registry_snapshot=rel(snapshot), registry_sha256=digest(raw), cohort=rel(cohort),
                question="在当前正式越权根因与独立待复核集上，Scanner 0.3.7 全项目检测的 Recall 和已裁独立误报 Precision 各是多少？",
                selection="正式根因固定于 registry 412 的 included。按之前全库复测的做法另报新窗待复核组与旧窗补录。运行项目全部生产范围、全部 12 个 Detector。",
                scoring="同一授权主体、受保护操作和效果才能匹配 GT，跨入口、版本配置或 Detector 重复命中计一根因。独立 FP 按同一项目同一授权主张和后果去重。范围外已知根因和待核项单列，分母包括未确认根因。",
                detectors=detectors, models=model_settings(detectors,False),
                budget=dict(max_output_tokens_per_taint=TAINT_MAX_OUTPUT_TOKENS, unit="每个正常放行的唯一请求先查字节级缓存，缺失时各发送一次。可达上限按全量静态候选逐项计算；无回执且提交不明的请求禁止自动重发。"),
                fingerprints={rel(p):file_hash(p) for p in sources}, root_counts={scope:sum(v["scope"]==scope for v in roots.values()) for scope in ("paper","window","old_window")})
    save(HERE / "manifest.json", meta)
    print("项目场景", len(jobs), "案例",len(selected),"根因",meta["root_counts"])


if __name__=="__main__":
    if (HERE / "manifest.json").exists():
        raise SystemExit("本轮清单已冻结")
    freeze()
