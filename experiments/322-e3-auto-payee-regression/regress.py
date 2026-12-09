"""Same-scope paired replay. Project and GT identities only select and score the panel."""
import argparse
from collections import defaultdict
from copy import deepcopy
from functools import partial
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

HERE = Path(__file__).resolve().parent
EX = HERE.parent
sys.path.insert(0, str(EX / "320-credit-bound-payee-regression"))
import regression as prior
from inputs import BASE, read, sha
from e3_project import build_bindings
from funding import AutoFunding
from semantics import either, path


def staking_controls(ir, entry, state, bindings, compiler):
    # Only in the control arm: recognize an after-write pull of the identical
    # principal operand on the successful exit, to self. Never use a fee instead.
    class IncludeLaterSelf(AutoFunding):
        def funding(self, amount, beneficiary, effect):
            normal = super().funding(amount, beneficiary, effect)
            if beneficiary != "U" or not effect.get("delta"):
                return normal
            paths = [path(p["c"]) for p in self.pulls if p["k"] == "asset_transfer_intent"
                     and p["i"] > effect["i"] and self.val(p["to"]) == "S" and self.val(p["from"]) == "U"
                     and self._value_id(effect["delta"]) is not None
                     and self._value_id(p["amount"]) == self._value_id(effect["delta"])]
            return either(normal, *paths)

    def measure(cls, omit, scenario=None):
        model = cls(ir, entry, state, bindings)
        model.pulls = [p for p in model.pulls if p["i"] not in omit]
        return prior.classify(model, compiler, scenario)

    model = AutoFunding(ir, entry, state, bindings)
    pulls = [p for p in model.pulls if p["k"] == "asset_transfer_intent" and model.val(p["from"]) == "U"]
    fees = [p for p in pulls if model.val(p["to"]) != "S"]
    principal = {p["i"] for p in pulls if model.val(p["to"]) == "S"}
    assert len(fees) == 2 and len(principal) == 1 and not model.payee_edges
    active = path(sorted({i for p in fees for i in p["c"]}))
    return {"fee_ids":[p["i"] for p in fees], "principal_ids":sorted(principal),
            "both_fees_only":measure(AutoFunding, principal, active),
            "later_self":measure(IncludeLaterSelf, set()),
            "later_self_without_fees":measure(IncludeLaterSelf, {p["i"] for p in fees}),
            "later_self_fees_only":measure(IncludeLaterSelf, principal, active)}


def panel_entry(ir, entry, state, bindings, compiler):
    model = AutoFunding(ir, entry, state, bindings)
    baseline = prior.SelfFunding(ir, entry, state)
    output = dict(baseline=prior.classify(baseline, compiler), automatic=prior.classify(model, compiler),
                  ir=entry["ir"], edges=dict(model.payee_edges), recipient_controls={})
    for idx in sorted({i for edges in model.payee_edges.values() for ids, _ in edges for i in ids}):
        changed = deepcopy(ir)
        pay, = [p for p in changed["effects"] if p["i"] == idx]
        # A distinct symbolic payee for this funding edge only. Keep the certified use fixed.
        pay["to"] = len(changed["values"])
        changed["frames"][pay["f"]]["args"][1] = pay["to"]
        changed["values"].append({"k":"symbol", "s":"substituted_payee", "o":[]})
        output["recipient_controls"][idx] = prior.classify(AutoFunding(changed, entry, state, bindings), compiler)
    # Frozen branch selections are measurement inputs only.
    branches = {
        "EUSDMiningIncentives":{"EUSD":[28],"burn":[29]},
        "Router":{"base_transferTo":[3,5],"base_transferFrom":[3,6],"base_balance_delta":[4],
                  "token_transferTo":[9,11],"token_transferFrom":[9,12],"token_balance_delta":[10]},
    }.get(entry["host"], {})
    output["branches"] = {name:prior.classify(model, compiler, path(ids)) for name, ids in branches.items()}
    return output


def run():
    cache = EX / "315-role-graph-regression"
    reference = read(cache / "positive-reference.json")
    keys = {tuple(e["key"]) for e in reference["evidence"].values()}
    sites = read(EX / "317-credit-decider-panel/sites.json")
    selected = defaultdict(list)
    for key, entry, state, profile, special in prior.samples(reference):
        selected[key[:3]].append((key, entry, state, profile, special))
    # Register every short-panel entry before the model replay, including #13 and #31.
    short_keys = {(s["job"],s["file"],s["host"],s["entry"]) for s in sites}
    index_by_ir, groups, panel, claims = {}, {}, {}, {}
    builds = read(BASE / "inputs.json.gz")
    for job in sorted({s["job"] for s in sites}):
        profile = builds[job]["profiles"][0]
        for gi, group in enumerate(read(BASE / "runs" / job / "01-graph.json.gz")["groups"]):
            for ei, e in enumerate(group["entries"]):
                if (job,e["host_file"],e["host"],e["signature"].split("(")[0]) in short_keys:
                    key = (job,1,gi,ei)
                    rows = selected[key[:3]]
                    if not any(item[0] == key for item in rows):
                        rows.append((key,e,group["state"],profile,False))

    assert sha((cache/"ir.zip").read_bytes()) == read(cache/"cache.json")["ir_zip_sha256"]
    with zipfile.ZipFile(cache / "ir.zip") as archive:
        for (job,n,gi), rows in selected.items():
            group = read(BASE / "runs" / job / f"{n:02}-graph.json.gz")["groups"][gi]
            profile = rows[0][3]
            bindings = build_bindings(group, job, profile)
            groups[f"{job}/{n}/{gi}"] = dict(ast=group["ast_sha256"], config=profile["config_sha256"],
                source_hashes={u["path"]:u["sha256"] for u in profile["sources"]},
                matched_definitions=len(bindings))
            for key, entry, state, _, special in rows:
                idx = entry["ir"]
                if idx in index_by_ir and index_by_ir[idx] != bindings:
                    raise ValueError("Ambiguous build for frozen IR")
                index_by_ir[idx] = bindings
                raw = archive.read(idx)
                assert sha(raw) == idx
                compiler = profile["compiler"]["version"]
                if special:
                    ir = json.loads(raw)
                    p = panel_entry(ir, entry, state, bindings, compiler)
                    panel[entry["host"]] = p
                    if entry["host"] == "MintableAutoCompundRelockBonus":
                        p["control"] = staking_controls(ir, entry, state, bindings, compiler)
                if key in keys:
                    result = prior.solve(raw,entry,state,compiler,list(key[:2]),partial(AutoFunding,bindings=bindings))
                    claims.update({c["id"]:c for c in result["claims"]})
    class ShortModel(AutoFunding):
        def __init__(self, ir, entry, state):
            super().__init__(ir, entry, state, index_by_ir[entry["ir"]])
    class Enabled(ShortModel):
        candidate = None
        def eligible_ledger(self, effect):
            return effect is self.candidate or super().eligible_ledger(effect)
    ev = prior.original.evaluate
    with patch.object(ev, "Projection", ShortModel), patch.object(ev, "Enabled", Enabled):
        small = ev.main()
    return {"panel":panel, "positive":prior.positive_results(reference,{"auto":claims}),
            "short_panel":small, "source_groups":groups, "positive_entries":len(keys)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    manifest = read(HERE / "manifest.json")
    for rel, digest in manifest["input_files"].items():
        if sha((EX.parent / rel).read_bytes()) != digest:
            raise ValueError(f"Changed experiment input: {rel}")
    results = json.loads(json.dumps(run()))
    from check_replay import check
    check(results)
    dest = HERE / "results.json"
    if args.freeze:
        with dest.open("x") as out:
            json.dump(results,out,indent=2)
            out.write("\n")
    else:
        assert results == read(dest)
    print("Verified paired E3 results, fee controls and positive evidence.")
