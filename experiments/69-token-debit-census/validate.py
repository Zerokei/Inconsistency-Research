"""Check census denominators, retrospective joins, source provenance and sample identity."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(name):
    return json.loads((HERE / name).read_bytes())


def summarize(data, review_file):
    reference = read("reference.json")
    previous = read("../68-public-substep-gt-scope/matrix.json")
    expected = {
        (r["mechanism"], f["case_id"], f["finding_id"])
        for r in previous["rows"] for f in r["findings"]
    }
    registered = {
        (r["mechanism"], f["case_id"], f["finding_id"])
        for r in reference["records"] for f in r["findings"]
    }
    assert registered == expected and len(expected) == 124
    assert len(reference["records"]) == len({m for m, _, _ in expected}) == 120
    positive = {r["mechanism"] for r in reference["records"]
                if r["class"] == "direct_missing_holder_authorization"}
    gt = [r for r in data["checks"] if r["kind"] == "gt"]
    assert {r["id"] for r in gt} == positive
    for r in reference["controls"] + [
        r["manual_review"] for r in reference["records"] if "manual_review" in r
    ]:
        path = r.get("path") or r["source_path"]
        assert sha256((ROOT / path).read_bytes()).hexdigest() == r["sha256"], path
    compatible = read("../67-public-substep-frequency/results.json")["active_with_bases"]["projects"]
    for project, counts in data["comparable67"]["projects"].items():
        assert counts["mutable"] == compatible[project]["mutable_entries"], project
    assert set(compatible) == set(data["comparable67"]["projects"])
    reviews = read(review_file)
    assert set(data["sample_ids"]) == {r["id"] for r in reviews}
    assert len(data["sample_ids"]) == len(reviews) == 12

    out = {}
    for group in ("registered", "runtime", "comparable67"):
        hit = {r["id"] for r in gt if any(o["site_priority"] for o in r["observed"].get(group, []))}
        missing = positive - hit
        n_findings = sum(m in hit for m, _, _ in registered)
        controls = [r for r in data["checks"] if r["kind"] not in {"gt", "upstream"}]
        observed_controls = [o for r in controls for o in r["observed"].get(group, [])]
        out[group] = dict(matched_mechanisms=sorted(hit), missed_or_out_of_scope=sorted(missing),
                          matched_finding_registrations=n_findings,
                          controls_observed=len(observed_controls),
                          control_entries_retained=sum(o["enters_priority"] for o in observed_controls),
                          control_debits_retained=sum(o["site_priority"] for o in observed_controls))
    out["random_sample"] = dict(Counter(r["class"] for r in reviews))
    return out
