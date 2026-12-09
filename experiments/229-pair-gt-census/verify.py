"""Read-only verification of the cohort, review anchors, and comparisons."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


@lru_cache
def source_lines(path):
    return (ROOT / path).read_text().splitlines()


def source_catalog(case):
    src = {s["path"]: s["sha256"] for s in case["source_files"] + case["assets"]
           if s["path"].endswith(".sol") or s.get("role") == "deployment-code"}
    meta = ROOT / case["metadata_path"]
    fixed = read(meta.parent / "assets/fixed-version.json")
    for file in fixed["files"]:
        path = (meta.parent / file["path"]).resolve().relative_to(ROOT).as_posix()
        src[path] = file["sha256"]
    return src


def verify_anchors(row_id, anchors, sources):
    for anchor in anchors:
        path, line = anchor["path"], anchor["line"]
        assert path in sources and 1 <= line <= len(source_lines(path)), (row_id, anchor)
        assert source_lines(path)[line-1].strip(), (row_id, anchor)
        assert sha256((ROOT / path).read_bytes()).hexdigest() == sources[path]


def main():
    manifest = read(HERE / "manifest.json")
    for path, digest in manifest["inputs"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    for filename, digest in manifest["review_sha256"].items():
        assert sha256((HERE / filename).read_bytes()).hexdigest() == digest, filename
    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert sha256(registry).hexdigest() == manifest["registry_sha256"]
    cases = {case["case_id"]: case for case in json.loads(registry)["cases"] if case["status"] == "classified"}
    for case in cases.values():
        for source in case["source_files"]:
            assert sha256((ROOT / source["path"]).read_bytes()).hexdigest() == source["sha256"]
    cohort = read(HERE / "cohort.json")
    findings = {(item["case"], item["finding"]) for row in cohort for item in row["items"]}
    assert findings == {(case_id, f["id"]) for case_id, case in cases.items() for f in
                        read(ROOT / case["metadata_path"])["evaluation_reference"]["judge"]}
    assert [row["ordinal"] for row in cohort] == list(range(1,172))
    assert len(findings) == sum(len(row["items"]) for row in cohort) == 191
    by_id = {row["id"]: row for row in cohort}
    sources_by_case = {case_id: source_catalog(case) for case_id, case in cases.items()}
    assert len(by_id) == 171 and sum(bool(row["scanner"]) for row in cohort) == 116
    reviews = {}
    sources_by_id = {}
    for index, name in enumerate(("first", "middle", "last")):
        batch = read(HERE / f"{name}.json")
        expected = {row["id"] for row in cohort[index*57:(index+1)*57]}
        assert len(batch) == 57 and {row["id"] for row in batch} == expected
        for row in batch:
            assert row["category"] in {"strict", "adjacent", "no_evidence"} and row["reason"].strip()
            sources = {path: digest for item in by_id[row["id"]]["items"]
                       for path, digest in sources_by_case[item["case"]].items()}
            sources_by_id[row["id"]] = sources
            verify_anchors(row["id"], row["anchors"], sources)
            if row["category"] == "strict":
                assert all(row.get(k) for k in ("a", "b", "p", "storage", "anchors"))
            reviews[row["id"]] = row
    for correction in read(HERE / "adjudications.json"):
        row = reviews[correction["id"]]
        assert row["category"] == correction["from"] and correction["reason"].strip()
        row["category"] = correction["to"]
        assert row["category"] in {"strict", "adjacent", "no_evidence"}
        verify_anchors(row["id"], correction["anchors"], sources_by_id[row["id"]])
    queue = read(ROOT / "experiments/205-all-pair-review/queue.json")
    judged = read(ROOT / "experiments/207-pair-taint/judgments.json")
    final = read(ROOT / "experiments/228-pair-reportability/results.json")
    assert len(queue) == len(judged) == len(final) == 17
    assert [r["pair"] for r in judged] == [r["pair"] for r in final] == list(range(1, 18))
    assert [r["gt"] or None for r in judged] == [r["gt"] or None for r in final]
    enqueued = {r["gt"] for r in judged if r["applicability"] == "supported"}
    alarms = {r["gt"] for r in final if r["reportability"] == "report" and r["gt"]}
    strict = {k for k, v in reviews.items() if v["category"] == "strict"}
    missed = strict - alarms
    uncovered = {r["id"] for r in cohort if not r["scanner"]}
    assert alarms == enqueued == {"7", "89", "97", "171"} and alarms <= strict & uncovered
    missed_cases = {item["case"] for k in missed & uncovered for item in by_id[k]["items"]}
    assert not any(missed_cases.intersection(pair["cases"]) for pair in queue)
    sort_key = lambda x: (0, int(x)) if x.isdigit() else (1, x)
    summary = {"registry_version": 247, "findings": len(findings), "roots": len(cohort),
               "categories": dict(Counter(r["category"] for r in reviews.values())),
               "uncovered_categories": dict(Counter(reviews[k]["category"] for k in uncovered)),
               "scanner_covered": len(cohort)-len(uncovered), "scanner_uncovered": len(uncovered),
               "overlay_covered": len(cohort)-len(uncovered-alarms), "overlay_uncovered": len(uncovered-alarms),
               "strict": sorted(strict, key=sort_key), "recovered_228": sorted(alarms, key=sort_key),
               "missed_by_pair": sorted(missed, key=sort_key),
               "missed_by_pair_and_scanner": sorted(missed & uncovered, key=sort_key)}
    if (HERE / "summary.json").exists():
        assert summary == read(HERE / "summary.json")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
