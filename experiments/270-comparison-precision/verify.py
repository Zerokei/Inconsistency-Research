"""只读检查冻结产物、来源哈希、两种基线的逐根命中和四组分数。"""
import gzip
from hashlib import sha256

from score import HERE, ROOT, adjudicated_counts, read, score


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify():
    for line in (HERE / "SHA256SUMS").read_text().splitlines():
        checksum, relative = line.split("  ", 1)
        assert digest(HERE / relative) == checksum, relative
    plan = read(HERE / "manifest.json")
    snapshot = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert sha256(snapshot).hexdigest() == plan["registry_sha256"]
    for path, checksum in plan["prior_inputs"].items():
        assert digest(ROOT / path) == checksum, path
    for detector in plan["selected_detectors"].values():
        assert digest(ROOT / detector["report"]) == detector["report_sha256"]

    actaint = read(ROOT / "experiments/264-actaint-gt-rescore/adjudications.json")
    roots = {row["root"] for row in actaint["reviews"]}
    cases = {row["case"] for row in actaint["reviews"]}
    assert len(cases) == 117 and len(roots) == 171 and len(actaint["reviews"]) == 191
    assert actaint["registry_version"] == plan["registry_version"]
    assert {r["root"] for r in actaint["reviews"] if r["status"] == "hit"} == set(plan["root_hits"]["actaint"])
    for key, directory in [("trace-4o", "268-trace-repo-corpus"), ("trace-luna-json", "269-trace-luna-json")]:
        frozen = read(ROOT / "experiments" / directory / "results.json")
        assert frozen["registry_version"] == plan["registry_version"]
        assert {c["case"] for c in frozen["cases"]} == cases
        assert {r["root"] for r in frozen["roots"]} == roots
        assert {r["root"] for r in frozen["roots"] if r["hit"]} == set(plan["root_hits"][key])
    scanner = read(HERE / "scanner.json")
    assert set(scanner["metrics"]["registered_gt_ids"]) == set(plan["root_hits"]["scanner"]) <= roots
    for key, hits in plan["root_hits"].items():
        ledger = read(HERE / f"{key}.json")
        for path, checksum in ledger["input_sha256"].items():
            assert digest(ROOT / path) == checksum, path
        groups = ledger["groups"]
        counts = adjudicated_counts(hits, groups)
        assert adjudicated_counts(hits + hits, groups + groups) == counts
        assert adjudicated_counts(hits, [{**g, "members": g["members"] * 2} for g in groups]) == counts
    assert score() == read(HERE / "results.json")
    print("四组冻结分数、输入哈希及 171 个 GT 身份已核验。")


if __name__ == "__main__":
    verify()
