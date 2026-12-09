"""Re-run the frozen 317 panel with one alternative E3 funding predicate."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PANEL = HERE.parent / "317-credit-decider-panel"
sys.path.insert(0, str(PANEL))
import evaluate
from pack import ROOT, put, read, sha
from semantics import both, either, eq, path


def funding_by_role(self, amount, beneficiary, effect):
    """The panel's designated collection role is self, normalized to S."""
    options = []
    for payment in self.pulls:
        if payment["k"] != "asset_transfer_intent" or payment["i"] >= effect["i"]:
            continue
        options.append(both(path(payment["c"]), eq(self.val(payment["from"]), "U"),
                            eq(self.val(payment.get("to")), "S")))
    return either(*options)


def replay():
    parent = read(PANEL / "manifest.json")
    lock = {k:parent[k] for k in ("cohort", "cohort_sha256", "dataset_sha256", "registry_version", "revision")}
    lock.update(question="Role-only E3 funding for caller to self in the 317 panel",
                scope="prior ERC20 payment on the same feasible path; 13 selected writes; no fresh model requests",
                model_budget=0, model=parent["model"], input_hashes={
                    p:sha((PANEL/p).read_bytes()) for p in ("manifest.json", "sites.json", "reference.json",
                    "receipt-hashes.json", "evaluate.py", "requests.json", "results.json")})
    assert sha((ROOT/lock["cohort"]).read_bytes()) == lock["cohort_sha256"]
    for key, digest in read(PANEL/"receipt-hashes.json").items():
        assert sha((PANEL/"receipts"/(key+".json")).read_bytes()) == digest
    previous = read(PANEL/"results.json")
    assert json.loads(json.dumps(evaluate.main())) == previous
    with patch.object(evaluate.Projection, "funding", funding_by_role):
        current = evaluate.main()
    return lock, dict(previous=previous["stats"], current=current["stats"], rows=current["rows"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    lock, results = replay()
    for name, data in (("manifest.json",lock), ("results.json",results)):
        if args.freeze:
            put(HERE/name,data)
        else:
            assert read(HERE/name) == json.loads(json.dumps(data))
    print(results["current"]["write"])
