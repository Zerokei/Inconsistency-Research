"""Freeze the two normally routed candidates verified by experiment 300."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EX = HERE.parent
BASE = EX / "300-scanner-downstream-context"
sys.path.insert(0, str(ROOT / "Scanner"))
sys.path.insert(0, str(EX / "_shared"))
from scanner import review as engine
from scanner.routing_review import request_bytes, taint_request
from scanner.source import canonical, digest
from src.detection.taint_budget import MAX_OUTPUT_TOKENS, check_request, prepare_request


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    engine.atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def check_files(pins):
    for name, expected in pins.items():
        if digest((ROOT / name).read_bytes()) != expected:
            raise ValueError(f"冻结文件已变化 {name}")


def freeze_scanner(parent):
    package = Path(engine.__file__).parent
    files = sorted(p for p in package.rglob("*") if p.suffix in {".py", ".cjs", ".json", ".txt"} and p.is_file())
    hashes = {p.relative_to(package).as_posix(): digest(p.read_bytes()) for p in files}
    assert digest(canonical(hashes)) == parent["scanner_implementation_sha256"]
    archive = HERE / f"scanner-{parent['scanner_version']}.zip"
    with ZipFile(archive, "w") as out:
        for path in files:
            entry = ZipInfo((Path("scanner") / path.relative_to(package)).as_posix())
            out.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)
    return archive


def collect(row, scan, expected, cohort, registry):
    case = row["case_id"]
    family = row["detector"]
    alias = f"{case}/{row['finding']}"
    root, = [key for key, value in cohort["included"].items() if alias in value["findings"]]
    record, = [r for r in registry["cases"] if r["case_id"] == case]
    assert record["status"] == "classified"
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        assert scan(row, folder) == expected[case]
        report = read(folder / "with_state/report.json")
        item, = [i for i in report["detectors"][family]["items"]
                 if i["review_task_id"] == expected[case]["with_state"]["task_id"]]
        meta = read(ROOT / row["project"] / "provenance.json")
        assert {s["path"]: (s["role"], s["sha256"]) for s in report["sources"]} == {
            path: (source["role"], source["sha256"]) for path, source in meta["sources"].items()}
        assert meta["sources"][item["path"]]["role"] == "production"
        scope_sha = digest((ROOT / row["project"] / row["scope"]).read_bytes())
        assert scope_sha == report["run_config"]["source_selection"]["sha256"]
        assert scope_sha in (meta.get("scope_sha256"), meta.get("normalized_scope_sha256"))
        assert item["status"] == "static_candidate" and item["downstream"]["complete"]

    profile = {**engine.load(family + ".json"), **engine.TAINT_SETTINGS, "max_output_tokens": MAX_OUTPUT_TOKENS}
    wire = request_bytes("taint", taint_request(family, item["task"], profile))
    assert prepare_request(wire) == wire and engine.TAINT_MAX_OUTPUT_TOKENS == MAX_OUTPUT_TOKENS
    check_request(wire, digest(wire))
    stages = {"taint": digest(wire)}
    first = expected[case]["with_state"]
    if first["next_stage"] == "decider":
        stages["decider"] = first["request_sha256"]
    else:
        assert stages["taint"] == first["request_sha256"]
    packet = HERE / "packets" / (family + ".json.gz")
    # The review wire preserves nested insertion order, including source document and decision keys.
    encoded = json.dumps(item, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    restored = json.loads(encoded)
    _, trail, _ = engine.review(family, restored, None, False)
    assert trail[0]["request_sha256"] == first["request_sha256"]
    assert request_bytes("taint", taint_request(family, restored["task"], profile)) == wire
    engine.atomic(packet, gzip.compress(encoded, mtime=0))
    return dict(case=case, root=root, finding=alias, detector=family, task_id=item["review_task_id"],
                contract=item["contract"], entry=item["entry"], line=item["line"], source=item["path"],
                compiler=first["compiler"], scope_sha256=scope_sha, source_sha256=meta["sources"][item["path"]]["sha256"],
                packet=str(packet.relative_to(ROOT)), evaluation_reference_sha256=record["evaluation_reference"]["sha256"],
                first_stage=first["next_stage"], requests=stages)


def main():
    if (HERE / "manifest.json").exists():
        raise SystemExit("输入已冻结。")
    active = read(ROOT / "datasets/cohorts/current.json")
    cohort = read(ROOT / active["cohort"])
    snapshot = EX / "301-overgrant-evaluation-r412/registry-r412.json.gz"
    raw = gzip.decompress(snapshot.read_bytes())
    assert digest(raw) == cohort["registry_sha256"] and raw == (ROOT / "datasets/manifest.json").read_bytes()
    registry = json.loads(raw)
    assert registry["registry_version"] == cohort["registry_version"] == 412
    parent, expected = read(BASE / "manifest.json"), read(BASE / "results.json")
    scope = parent["projects"]
    assert [p["detector"] for p in scope] == ["A1", "C1"]
    prefixes = [p["project"] + "/" for p in scope] + [str(Path(p["state"]).parent) + "/" for p in scope]
    pins = {p: sha for p, sha in parent["sha256"].items() if p.startswith(tuple(prefixes))}
    pins[active["cohort"]] = active["cohort_sha256"]
    pins[str((BASE / "results.json").relative_to(ROOT))] = parent["results_sha256"]
    check_files(pins)
    scan = runpy.run_path(str(BASE / "verify.py"))["scan_project"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda row: collect(row, scan, expected, cohort, registry), scope))
    archive = freeze_scanner(parent)
    for path in [snapshot, archive, BASE / "manifest.json", BASE / "verify.py", EX / "294-target-candidate-review/scores.json",
                 EX / "299-recovered-candidate-review/results.json", EX / "283-scanner-r405-evaluation/transport.py",
                 *[ROOT / r["packet"] for r in rows], *[ROOT / p["project"] / "provenance.json" for p in scope]]:
        pins[str(path.relative_to(ROOT))] = digest(path.read_bytes())
    save(HERE / "manifest.json", dict(experiment=302, registry_version=412, registry_snapshot=str(snapshot.relative_to(ROOT)),
         registry_sha256=digest(raw), cohort=active["cohort"], question="补齐下游实现后，两个未决入口能否经正常流程命中原登记根因？",
         selection="实验 300 已核验的两个原审生产入口，使用相同场景、源码与编译器。排除源码缺失对照。每个正常阶段最多提交一次。",
         evaluation="在本地将最终确认的效果与登记 finding 逐项比对。Vader 要求对应指定成员既有 LP 抵押，Yield 要求对应 LP 持有人的 Router 额度。",
         scanner_version=parent["scanner_version"], scanner_sha256=parent["scanner_implementation_sha256"], scanner_archive=str(archive.relative_to(ROOT)),
         models=engine.model_settings(["A1","C1"], False), prompt_source="Scanner/scanner/config，按实现指纹及各阶段请求字节锁定。",
         limits=dict(decider=1, taint=2, max_taint_output_tokens=MAX_OUTPUT_TOKENS), candidates=rows, sha256=pins))
    save(HERE / "checkpoint.json", dict(stage="static_queue_frozen", candidates=2, reviewed=0))
    print("已核对两份原审范围及场景，冻结 2 个候选。")


if __name__ == "__main__":
    main()
