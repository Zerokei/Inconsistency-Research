"""Verify retrospective counts and references against frozen inputs. No scanner run."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BULK = ROOT / "experiments/283-scanner-r405-evaluation"
RESCAN = ROOT / "experiments/284-scanner-audit-scope"


def read(path):
    return json.loads(path.read_bytes())


def digest(content):
    return hashlib.sha256(content).hexdigest()


def verify_archive(index):
    # Use the original objects; current Explorer or RPC responses can differ.
    count = Counter()
    for row in index.values():
        ref = row["archive_git_tree"] + ":" + row["archive_file"]
        content = subprocess.check_output(["git", "cat-file", "blob", ref], cwd=ROOT)
        source = json.loads(content)
        if isinstance(source, dict) and "result" in source:
            source = source["result"]
        if isinstance(source, list):
            source = source[0]
        args = source["ConstructorArguments"].removeprefix("0x")
        assert len(bytes.fromhex(args)) == row.get("encoded_constructor_args_bytes", 0)
        if args:
            count["constructor"] += 1
            abi = json.loads(source["ABI"])
            params = next(x["inputs"] for x in abi if x["type"] == "constructor")
            assert [[p.get("name", ""), p["type"]] for p in params] == row["constructor_abi_types"]
            if any(p["type"] == "address" or p["type"].startswith("address[") for p in params):
                count["address_argument"] += 1
        if str(source.get("Proxy")) == "1" and source.get("Implementation"):
            count["proxy"] += 1
            assert row.get("explorer_proxy_implementation_record")
    assert len(index) == 58 and count == {"constructor": 27, "address_argument": 23, "proxy": 3}


def verify():
    manifest = read(HERE / "manifest.json")
    inventory = read(HERE / "inventory.json")
    for path, expected in manifest["historical_evidence_sha256"].items():
        assert digest((ROOT / path).read_bytes()) == expected, path
    frozen_ids = set()
    asset_counts = Counter()
    for source, pin in manifest["registry_snapshots"].items():
        raw = gzip.decompress((ROOT / pin["snapshot"]).read_bytes())
        assert digest(raw) == pin["sha256"], source
        for row in json.loads(raw)["cases"]:
            assert row["case_id"] not in frozen_ids
            frozen_ids.add(row["case_id"])
            for asset in row.get("assets", []):
                path = Path(asset["path"])
                if path.name == "instance-bindings.json" or path.parent.name == "storage-snapshots":
                    value = (ROOT / path).read_bytes()
                    assert digest(value) == asset["sha256"], path
                    if path.name == "instance-bindings.json":
                        asset_counts["graph"] += 1
                    else:
                        decoded = json.loads(value)
                        kind = "physical" if "storage" in decoded else decoded["kind"]
                        asset_counts[kind] += 1
    assert asset_counts == {"graph": 7, "physical": 2, "execution_observation": 1}, asset_counts
    case_rows = inventory["case_inventory"]
    assert len(case_rows) == len(frozen_ids) == 317
    assert frozen_ids == {r["case_id"] for r in case_rows}
    assert Counter(r["group"] for r in case_rows) == manifest["observed_counts"]["case_directories"]
    projects = inventory["direct_projects"]
    assert set(projects) == {"Stader", "Vader", "Decent", "TraitForge", "Phoenix Finance", "Yield", "Carrot", "Wildcat"}
    assert sum(p["instance_context_delivered"] for p in projects.values()) == 6
    formal = read(BULK / "formal-inputs.json")["cases"]
    fixture, = [job["fixture"] for case in formal.values() for job in case["direct"].values() if job.get("fixture")]
    raw_fixture = (ROOT / fixture["path"]).read_bytes()
    assert digest(raw_fixture) == fixture["sha256"]
    assert json.loads(raw_fixture)["kind"] == "synthetic_audit_fixture"
    artifacts = [r["neutral_context_artifacts"] for r in formal.values() if r["neutral_context_artifacts"]]
    assert len(artifacts) == 7 and sum(map(len, artifacts)) == 9
    reports = list((BULK / "runs").rglob("report.json"))
    assert len(reports) == 267
    actual = [path.relative_to(BULK / "runs").parts[1] for path in reports if read(path).get("fixture_sha256")]
    assert actual == ["yield-m7"], actual
    indexes = [read(RESCAN / sub / "index.json")["jobs"] for sub in ("formal-c4", "pending-c4", "deployments")]
    assert [len(jobs) for jobs in indexes] == [41, 49, 101]
    assert all(not job.get("fixture") for jobs in indexes for job in jobs)
    deployment_cases = {case for job in indexes[2] for case in job["cases"]}
    assert Counter(case.split("/")[0] for case in deployment_cases) == {"test_cases": 58, "pending_review": 23}
    reports_284 = list((RESCAN / "runs").rglob("report.json"))
    assert len(reports_284) == 350 and not any(read(path).get("fixture_sha256") for path in reports_284)
    reports_286 = list((ROOT / "experiments/286-scanner-static-inputs/results").glob("*/report.json.gz"))
    assert len(reports_286) == 23
    assert all(not json.loads(gzip.decompress(path.read_bytes())).get("fixture_sha256") for path in reports_286)
    descriptors = read(ROOT / "datasets/scanner_inputs/r405/index.json")["packages"]
    with_descriptors = [row for row in case_rows if row.get("scanner_input_descriptors_r405")]
    assert len(with_descriptors) == 172 and len(descriptors) == 187
    assert {path for row in with_descriptors for path in row["scanner_input_descriptors_r405"]} == set(descriptors)
    assert len({row["registry_project"] for row in with_descriptors}) == 85
    verify_archive(read(HERE / "explorer-index.json"))
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", (HERE / "REPORT.md").read_text()):
        assert (HERE / target.partition("#")[0]).exists(), target
    print("317 案；8 个项目，其中 6 个有实例关系；283 和 284 的实际 fixture 用量分别为 1/267、0/191。证据指纹和历史归档核对通过。")


if __name__ == "__main__":
    verify()
