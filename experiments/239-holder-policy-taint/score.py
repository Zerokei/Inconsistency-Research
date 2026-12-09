"""Verify post-receipt mechanism reviews and count distinct entries and registered roots."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def scores():
    manifest = read(HERE/"manifest.json")
    rows = read(HERE/"results.json")
    reviews = read(HERE/"adjudications.json")
    entries, roots = [], {}
    for job, row, review in zip(manifest["jobs"], rows, reviews, strict=True):
        i = job["id"]
        assert i == row["id"] == review["id"] and row["entry"] == job["entry"]
        receipt = HERE/"receipts"/f"{i:02}.json"
        assert sha256(receipt.read_bytes()).hexdigest() == review["receipt_sha256"]
        reference = ROOT/"datasets/test_cases"/job["case"]/"description/assets/evaluation-reference.json"
        assert sha256(reference.read_bytes()).hexdigest() == review["gt_reference_sha256"]
        assert review["target"] in [f["id"] for f in read(reference)["findings"]]
        root = (job["case"],review["target"])
        state = roots.setdefault(root,dict(covered=False,entries=[]))
        reported = row.get("reportability") == "report"
        same = review["reported_target_mechanism"]
        assert type(same) is bool and review["reason"].strip()
        assert not same or (row["status"] == "completed" and reported)
        state["entries"].append(i)
        state["covered"] |= same
        entries.append(dict(id=i,entry=job["entry"],case=job["case"],report=reported,
                            reported_target_mechanism=same,implementation=row.get("implementation"),
                            severity=row.get("severity"),status=row["status"]))
    return dict(entries=entries, roots=[dict(case=c,target=f,**v) for (c,f),v in roots.items()],
                statuses=dict(Counter(row["status"] for row in rows)),tasks=len(entries),
                reports=sum(e["report"] for e in entries),
                correct_entries=sum(e["reported_target_mechanism"] for e in entries),
                target_roots=len(roots),covered_roots=sum(r["covered"] for r in roots.values()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze",action="store_true")
    result=scores()
    file=HERE/"scores.json"
    if p.parse_args().freeze and not file.exists():
        with file.open("x") as stream:
            json.dump(result,stream,ensure_ascii=False,indent=2)
            stream.write("\n")
    assert read(file)==result
    print({k:v for k,v in result.items() if k not in {"entries","roots"}})
