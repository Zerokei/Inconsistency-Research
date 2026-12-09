"""Reconcile the independently reviewed GymVaultsBank alert with frozen registry 237."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE / name).read_bytes())


def score():
    target, = (t for t in read("../192-business-config-project-ast/manifest.json")["targets"]
               if t["contract"] == read("manifest.json")["target"])
    contract = target["contract"]
    finding = "AC-INIT-BANK-01"
    root, = (r for r in read("../183-business-config-corpus/baseline.json")
             if any(i["case"] == target["case_id"] and i["finding"] == finding for i in r["items"]))
    inventory = read("inventory.json")
    entry, = (r for r in inventory if r["entry"] == "initialize" and r["instance"] == contract
              and r["source"] == target["source_sha256"])
    key = entry["key"]
    groups, routes, verdicts = read("cohort.json"), read("routes.json"), read("taint/evaluated.json")
    owners = {r[0] for r in read("owner-proofs.json")}
    assert set(groups) == {r["key"] for r in inventory} == owners | set(routes)
    assert owners.isdisjoint(routes)
    assert set(verdicts) == set(read("taint/requests.json")) == {
        k for k, route in routes.items() if route in ("direct_proved", "concern", "insufficient")}
    # The one terminal alert was reviewed against the registered entry, field and callee.
    # A change in the alert set requires fresh adjudication.
    assert set(verdicts) == {key} and routes[key] == "concern"
    verdict = verdicts[key]
    assert verdict["status"] == "completed" and verdict["verdict"] == "confirmed"
    relation, = entry["evidence"]
    assert relation["field"] == "rewardPoolInfo.rewardToken" and relation["write"] == 114
    assert {u["line"] for u in relation["uses"] if u["kind"] == "interface_call"} == {381, 700}
    assert {114, 381, 700} <= set(verdict["answer"]["source_lines"])
    receipt = (HERE / "taint/receipts" / f"{key}-taint.json").read_bytes()
    assert hashlib.sha256(receipt).hexdigest() == verdict["receipt_sha256"]
    return dict(registry_version=237, root=root["id"], finding=finding, entry=contract + ".initialize",
                TP=1, Other_TP=0, FP=0, FN=0, pending=0, recall=1, precision=1,
                candidates=len(groups), owner_exclusions=len(owners), decider=len(routes),
                reused_decider=1, taint=len(verdicts), receipt_sha256=verdict["receipt_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    result = score()
    if args.freeze and not (HERE / "scores.json").exists():
        with (HERE / "scores.json").open("x") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    assert read("scores.json") == result
    print(result)
