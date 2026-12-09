"""只读复核输入、逐项身份、引用和覆盖交集。"""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def summarize(rows):
    counts = defaultdict(Counter)
    cases = defaultdict(set)
    mechanisms = {}
    for row in rows:
        verdict, case, mid = row["verdict"], row["case_id"], row["mechanism_id"]
        counts[verdict]["findings"] += 1
        cases[verdict].add(case)
        pair = verdict, row["already_covered"]
        if mid in mechanisms:
            assert mechanisms[mid] == pair, mid
        else:
            mechanisms[mid] = pair
            counts[verdict]["mechanisms"] += 1
            counts[verdict]["already_covered"] += int(row["already_covered"])
    return {v: dict(c, cases=len(cases[v])) for v, c in counts.items()}


def verify():
    manifest = json.loads((HERE / "manifest.json").read_text())
    for path, expected in manifest["sha256"].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected, path
    base = json.loads((ROOT / manifest["identity_and_coverage"]).read_text())
    result = json.loads((HERE / "review.json").read_text())
    assert result["registry_version"] == base["registry_version"] == manifest["registry_version"]
    identities = {(r["case_id"], r["finding_id"]): r for r in base["findings"]}
    rows = result["findings"]
    assert len(rows) == len(identities)
    assert {(r["case_id"], r["finding_id"]) for r in rows} == set(identities)
    lines = {}
    for row in rows:
        prior = identities[row["case_id"], row["finding_id"]]
        assert row["mechanism_id"] == prior["mechanism_id"]
        assert row["already_covered"] == prior["already_covered"]
        assert row["verdict"] in manifest["verdicts"] and row["reason"]
        for ref in row["refs"]:
            path, number = ref.rsplit(":", 1)
            assert path in manifest["sha256"], path
            if path not in lines:
                lines[path] = len((ROOT / path).read_bytes().splitlines())
            assert 1 <= int(number) <= lines[path], ref
    assert result["summary"] == summarize(rows)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    verify()
