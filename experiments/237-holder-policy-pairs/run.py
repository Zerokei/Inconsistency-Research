"""Run the source-only detector in two stages. With no flags, replay and verify frozen results."""
import argparse
import gzip
import json
import re
import subprocess
import sys
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREVIOUS = HERE.parent / "236-holder-policy-a"
baseline = run_path(str(PREVIOUS / "run.py"))
checked, digest, read, save = (baseline[k] for k in ("checked", "digest", "read", "save"))


def sources_id(units):
    if not units or any(set(u) != {"unit","path","target_scope","text"} or
                        not re.fullmatch(r"u[0-9]+", u["path"]) for u in units):
        raise ValueError("Expected neutral source units")
    if len(units) != len({u["path"] for u in units}):
        raise ValueError("Duplicate source path")
    return digest(json.dumps(units, sort_keys=True, separators=(",", ":")).encode())


def select(units):
    identity = sources_id(units)
    groups = baseline["select_a"](units)
    anchors = node(HERE / "pairs.cjs", dict(units=units,seeds=groups))
    return dict(source_sha256=identity, groups=groups, anchors=anchors)


def node(script, payload):
    return json.loads(subprocess.check_output(["node", str(script)], input=json.dumps(payload).encode()))


def pair(units, seeds):
    if sources_id(units) != seeds["source_sha256"]:
        raise ValueError("A inventory and input refer to different source")
    groups = seeds["groups"]
    holder = node(HERE / "pairs.cjs", dict(units=units, seeds=groups, anchors=seeds["anchors"]))
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        lib = run_path(str(baseline["V1"] / "run.py"))["helpers"](work)
        specs = []
        for unit in units:
            raw = unit["text"].encode()
            (work / unit["path"]).write_bytes(raw)
            specs.append({**{k:unit[k] for k in ("unit","path","target_scope")}, "sha256":digest(raw)})
        save(work / "units.json", specs)
        save(work / "seeds.json", [g["v1"] for g in groups])
        v1 = json.loads(subprocess.check_output(["node", str(baseline["V1"] / "detect.cjs"), "pairs",
                                                 str(work), str(lib), str(work / "seeds.json")]))
    directed = {}
    def include(contract, a, b, loc_a, loc_b, branch):
        key = contract, a, tuple(loc_a), b, tuple(loc_b)
        directed.setdefault(key, dict(contract=contract,a=a,b=b,locations={"a":loc_a,"b":loc_b},branches=[]))
        if branch not in directed[key]["branches"]:
            directed[key]["branches"].append(branch)
    for group in v1:
        for item in group["pairs"]:
            include(group["contract"], item["a"], item["b"], item["locations"]["a"], item["locations"]["b"], "v1")
    for group in holder:
        for task in group["tasks"]:
            for ref in task["references"]:
                a, b = task["location"], ref["location"]
                include(group["contract"], task["a"], ref["signature"], [a["unit"], a["line"]],
                        [b["unit"], b["line"]], "holder_policy")
    return dict(directed_pairs=list(directed.values()), v1=v1, holder_policy=holder)


def brief(results):
    return {t["a"]:[r["signature"] for r in t["references"]]
            for group in results["holder_policy"] for t in group["tasks"]}


def evaluation(inputs, old, registry, candidates, m, out):
    # Labels and source mutations are confined to this post-freeze function.
    scores = {}
    for case, expected in m["target_reference"].items():
        roots = candidates[case]["holder_policy"]
        tasks = [t for root in roots for t in root["tasks"]]
        expected_as = old["evaluation"]["target_entries"][case]
        scores[case] = {"reference_pairs":brief(candidates[case]),
                        "v1_pairs":sum(len(g["pairs"]) for g in candidates[case]["v1"]),
                        "target_entries":[]}
        for a in expected_as:
            for t in tasks:
                if t["a"] != a or t["witness"]["policy"] != expected["predicate"] or t["witness"]["record"] != expected["record"]:
                    continue
                w = t["witness"]
                # A fixed zero address checked by a burn hook is a literal, not an entry participant.
                participants = set(w["checked_subjects"]) - {"0"}
                if (w["holder"] != expected["holder"] or participants != set(expected["checked"]) or
                    w["policy_arguments"] != expected["policy_arguments"] or w["effect"] != expected["effect"] or
                    w.get("grant_when_nonzero") != expected.get("grant_when_nonzero")):
                    continue
                if any(r["signature"] == expected["b"] and any(e["subject"] == "from" and
                       e["policy_identity"] == w["policy_identity"] and e["required_value"] is False and
                       e["declaration"] == t["declaration"] and e["holder"] == expected["reference_holder"]
                       for e in r["evidence"]) for r in t["references"]):
                    scores[case]["target_entries"].append(a)
                    break
        scores[case]["all_target_entries"] = set(expected_as) == set(scores[case]["target_entries"])
    fixed = old["evaluation"]["fixed_control"]
    sample = registry[fixed["case"]]
    assert sample["fixed_version_status"] == "verified"
    fixed_units = baseline["load_units"](fixed["units"], sample["fixed_source_files"])
    controls = {}

    def control(name, units):
        seed = select(units)
        pred = pair(units,seed)
        controls[name] = dict(source_sha256=seed["source_sha256"],
                              holder_a=sorted(e["signature"] for g in seed["anchors"] for e in g["entries"]), references=brief(pred))
        return controls[name]

    control("ethena_verified_fix", fixed_units)
    lens, = inputs["lens-m8"]
    grant = "if (to != address(0) && _hasTokenGuardianEnabled(msg.sender))"
    hook = "if (from != address(0) && _hasTokenGuardianEnabled(from))"
    mutations = [
        ("lens_revocation", lens, grant, "require(to == address(0));\n        "+grant),
        ("lens_holder_guarded", lens, grant, grant.replace("_hasTokenGuardianEnabled(msg.sender)",
         "(_hasTokenGuardianEnabled(msg.sender) || _hasTokenGuardianEnabled(ownerOf(tokenId)))")),
        ("lens_reference_checks_recipient", lens, hook, hook.replace("Enabled(from)", "Enabled(to)")),
    ]
    eth, = inputs["ethena-m1"]
    role = "if (hasRole(FULL_RESTRICTED_STAKER_ROLE, from) && to != address(0))"
    mutations.append(("ethena_reference_other_role", eth, role, role.replace("FULL_", "SOFT_")))
    for name, source, before, after in mutations:
        assert source["text"].count(before) == 1
        control(name, [{**source, "text":source["text"].replace(before,after)}])
    bind = "ERC721.ownerOf(tokenId) == from"
    assert lens["text"].count(bind) == 2
    control("lens_reference_other_token", [{**lens, "text":lens["text"].replace(bind,"ERC721.ownerOf(tokenId + 1) == from")}])
    gate = "if (hasRole(FULL_RESTRICTED_STAKER_ROLE, caller) || hasRole(FULL_RESTRICTED_STAKER_ROLE, receiver))"
    assert eth["text"].count(gate) == 1
    caller_or_receiver = "require(_owner == caller || _owner == receiver);\n    " + gate
    control("ethena_holder_is_checked_participant", [{**eth, "text":eth["text"].replace(gate,caller_or_receiver)}])
    for name in ("ethena_verified_fix", "lens_revocation", "lens_holder_guarded", "ethena_holder_is_checked_participant"):
        assert not controls[name]["holder_a"] and not controls[name]["references"], name
    for name, case in (("lens_reference_checks_recipient","lens-m8"), ("ethena_reference_other_role","ethena-m1")):
        assert set(controls[name]["holder_a"]) == set(old["evaluation"]["target_entries"][case])
        assert not controls[name]["references"], name
    assert controls["lens_reference_other_token"]["references"] == {"approve(address,uint256)":["burn(uint256)"]}
    save(out / "controls.json", controls)
    save(out / "scores.json", scores)


def run(out):
    m = read(HERE / "manifest.json")
    old = json.loads(checked(PREVIOUS / "manifest.json", m["input_manifest_sha256"]))
    for path, sha in (old["code_sha256"] | m["code_sha256"]).items():
        checked(ROOT / path, sha)
    data = gzip.decompress((PREVIOUS / "registry.json.gz").read_bytes())
    assert digest(data) == old["registry_sha256"] == m["registry_sha256"]
    registry = {r["case_id"]:r for r in json.loads(data)["cases"]}
    inputs = {s["case"]:baseline["load_units"](s["units"],registry[s["case"]]["source_files"]) for s in old["samples"]}
    save(out / "seeds.json", {case:select(units) for case, units in inputs.items()})
    seeds = read(out / "seeds.json")
    save(out / "candidates.json", {case:pair(units,seeds[case]) for case, units in inputs.items()})
    baseline_seeds = read(PREVIOUS / "results/inventory.json")
    assert {k:v["groups"] for k,v in seeds.items()} == baseline_seeds
    evaluation(inputs, old, registry, read(out / "candidates.json"), m, out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--select-a", action="store_true", help="Read neutral source units from stdin")
    mode.add_argument("--find-b", type=Path, help="Read the same units from stdin and load the saved A inventory")
    mode.add_argument("--out", type=Path, help="Rebuild under a new directory")
    args = p.parse_args()
    if args.select_a:
        print(json.dumps(select(json.load(sys.stdin))))
    elif args.find_b:
        print(json.dumps(pair(json.load(sys.stdin), read(args.find_b))))
    elif args.out:
        args.out.mkdir(exist_ok=False)
        run(args.out)
    else:
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            run(work)
            saved = HERE / "results"
            assert {p.name for p in work.iterdir()} == {p.name for p in saved.iterdir()}
            for path in work.iterdir():
                assert path.read_bytes() == (saved/path.name).read_bytes(), path
        print("Verified all frozen seeds, candidates, scores and controls.")
