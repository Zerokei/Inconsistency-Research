"""Run both A selectors on fresh source. Compare with labels only after freezing the inventory."""
import argparse
import gzip
from hashlib import sha256
import json
import re
import sys
from pathlib import Path
from runpy import run_path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
V1 = HERE.parent / "234-a-first-pair-replay"


def digest(data):
    return sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Frozen input differs: {path}")
    return data


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def load_units(bundle, case_files):
    sources = []
    assert len(bundle) == len(case_files)
    for spec, source in zip(bundle, case_files, strict=True):
        assert (source["path"], source["sha256"], source.get("target_scope")) == (
            spec["origin"], spec["sha256"], spec["target_scope"])
        data = checked(ROOT / spec["origin"], spec["sha256"])
        sources.append({**{k:spec[k] for k in ("unit","path","target_scope")}, "text":data.decode()})
    return sources


def holder(units):
    return json.loads(subprocess.check_output(["node", str(HERE/"select.cjs")],
                                              input=json.dumps(units).encode()))


def original(units, lib, folder):
    folder.mkdir()
    specs = []
    for source in units:
        raw = source["text"].encode()
        (folder/source["path"]).write_bytes(raw)
        specs.append({**{k:source[k] for k in ("unit","path","target_scope")}, "sha256":digest(raw)})
    save(folder/"units.json", specs)
    return json.loads(subprocess.check_output(["node", str(V1/"detect.cjs"), "seeds", str(folder), str(lib)]))


def combine(new, old):
    assert len(new) == len(old)
    combined = []
    for g, v in zip(new, old, strict=True):
        assert (g["contract"], len(g["entries"])) == (v["contract"], v["entries"])
        prior = {(s["signature"], *s["location"]) for s in v["seeds"]}
        rows = []
        for e in g["entries"]:
            at = e["location"]
            key = e["signature"], at["unit"], at["line"]
            branches = []
            if key in prior:
                prior.remove(key)
                branches.append("v1")
            if e["witnesses"]:
                branches.append("holder_policy")
            rows.append({**e, "selected_by":branches})
        assert not prior
        combined.append(dict(contract=g["contract"], entries=rows, v1=v))
    return combined


def select_a(units):
    """Production selection path; accepts only neutral source units, independent of reference pairs."""
    allowed = {"path","unit","text","target_scope"}
    names = [u["path"] for u in units]
    if not units or len(set(names)) != len(names) or any(not re.fullmatch(r"u[0-9]+", n) for n in names):
        raise ValueError("Expected unique neutral file IDs such as u001")
    for unit in units:
        if set(unit) != allowed:
            raise ValueError("Expected only path, unit, text and target_scope")
    with TemporaryDirectory() as folder:
        base = Path(folder)
        lib = run_path(str(V1/"run.py"))["helpers"](base)
        return combine(holder(units), original(units, lib, base/"input"))


def selected(groups):
    return {e["signature"] for g in groups for e in g["entries"] if e["witnesses"]}


def run(out):
    m = read(HERE/"manifest.json")
    registry = gzip.decompress((HERE/"registry.json.gz").read_bytes())
    assert digest(registry) == m["registry_sha256"]
    cases = {r["case_id"]:r for r in json.loads(registry)["cases"]}
    for name, checksum in m["code_sha256"].items():
        checked(ROOT/name, checksum)
    inputs = {}
    candidates = {}
    for sample in m["samples"]:
        case = cases[sample["case"]]
        assert case["directory"].startswith("datasets/test_cases/")
        units = load_units(sample["units"], case["source_files"])
        inputs[sample["case"]] = units
        candidates[sample["case"]] = select_a(units)
    save(out/"inventory.json", candidates)

    # From here onwards the checks are developer-known evaluation fixtures.
    inventory = read(out/"inventory.json")
    base = m["evaluation"]["baseline_inventory"]
    old = json.loads(gzip.decompress(checked(ROOT/base["path"], base["sha256"])))
    counts = {}
    for case, groups in inventory.items():
        assert [g["v1"] for g in groups] == old[base["keys"][case]]["groups"]
        rows = [e for g in groups for e in g["entries"]]
        by_rule = {rule:[e["signature"] for e in rows if rule in e["selected_by"]]
                   for rule in ("v1","holder_policy")}
        counts[case] = dict(entries=len(rows), **by_rule, union=sum(bool(e["selected_by"]) for e in rows))
        assert set(by_rule["holder_policy"]) == set(m["evaluation"]["target_entries"][case])
    fixed = m["evaluation"]["fixed_control"]
    fixed_case = cases[fixed["case"]]
    assert fixed_case["fixed_version_status"] == "verified"
    fixed_out = holder(load_units(fixed["units"], fixed_case["fixed_source_files"]))
    save(out/"ethena-fixed.json", fixed_out)
    fixed_seen = {e["signature"] for g in fixed_out for e in g["entries"]}
    assert set(m["evaluation"]["target_entries"][fixed["case"]]) <= fixed_seen
    assert not selected(fixed_out)
    nft, = inputs["lens-m8"]
    # Restrict the real grant/revoke entry to revocations; a second control enforces the holder's policy.
    term = "if (to != address(0) && _hasTokenGuardianEnabled(msg.sender))"
    assert nft["text"].count(term) == 1
    controls = {}
    for key, condition in {
        "revocation_only": "require(to == address(0));\n        "+term,
        "holder_also_guarded": "if (to != address(0) && (_hasTokenGuardianEnabled(msg.sender) || _hasTokenGuardianEnabled(ownerOf(tokenId))))",
    }.items():
        source = nft["text"].replace(term, condition)
        result = holder([{**nft, "text":source}])
        assert any(e["signature"]=="approve(address,uint256)" for g in result for e in g["entries"])
        controls[key] = dict(source_sha256=digest(source.encode()), selected=sorted(selected(result)))
        assert not controls[key]["selected"]
    score = dict(cases=counts, ethena_fixed_selected=sorted(selected(fixed_out)), lens_controls=controls)
    save(out/"scores.json",score)
    print(json.dumps(score, ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    operation = cli.add_mutually_exclusive_group()
    operation.add_argument("--select-a", action="store_true", help="Only select A, with neutral JSON units on stdin")
    operation.add_argument("--out", type=Path, help="Rebuild in a new directory. Default verifies frozen results.")
    arg = cli.parse_args()
    if arg.select_a:
        print(json.dumps(select_a(json.load(sys.stdin)), ensure_ascii=False))
    elif arg.out:
        arg.out.mkdir(exist_ok=False)
        run(arg.out)
    else:
        with TemporaryDirectory() as folder:
            tmp = Path(folder)
            run(tmp)
            saved = HERE/"results"
            assert {p.name for p in saved.iterdir()} == {p.name for p in tmp.iterdir()}
            for p in tmp.iterdir():
                assert p.read_bytes() == (saved/p.name).read_bytes(), p.name
