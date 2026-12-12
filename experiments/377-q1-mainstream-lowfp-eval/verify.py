"""Check package identity, source/validator references and optionally replay both solc names."""
import argparse
import hashlib
import json
import posixpath
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILL = ROOT / ".agents/skills/q1-blind-formalize"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def compile_units(compiler, request):
    request["settings"]["outputSelection"] = {"*": {"*": ["abi", "evm.methodIdentifiers", "evm.bytecode.object"]}}
    proc = subprocess.run([str(compiler), "--standard-json"], input=json.dumps(request).encode(),
                          check=True, stdout=subprocess.PIPE)
    result = json.loads(proc.stdout)
    errors = [e.get("formattedMessage", e["message"]) for e in result.get("errors", []) if e["severity"] == "error"]
    require(not errors, "\n".join(errors))
    return result["contracts"]


def check_build(folder, pkg, group, receipt, bind, api, compiler_dir):
    compiler = compiler_dir.resolve() / ("solc-" + receipt["version"])
    require(sha(compiler.read_bytes()) == receipt["compiler_sha256"], f"compiler fingerprint: {compiler}")
    cfg = read(folder / "build.json")["groups"][group]
    original = {"language": "Solidity", "sources": {}, "settings": dict(cfg["settings"])}
    remaps = set()
    for local, children in cfg["units"].items():
        unit = bind[local]
        content = (folder / local).read_bytes().decode()
        original["sources"][unit] = {"content": content}
        for spec, child in zip(api["imports"](content), children, strict=True):
            key = posixpath.normpath(posixpath.join(posixpath.dirname(unit), spec)) if spec.startswith(".") else spec
            if key != bind[child]:
                remaps.add(f"{unit}:{key}={bind[child]}")
    if remaps:
        original["settings"]["remappings"] = sorted(remaps)
    neutral = api["build"](folder, group)
    original_out = compile_units(compiler, original)
    neutral_out = compile_units(compiler, neutral)
    contracts = {}
    emitted = 0
    host = pkg["entry"].split(".")[0]
    found = False
    for local in cfg["units"]:
        a = original_out.get(bind[local], {})
        b = neutral_out.get("units/a/b/d/e/f/g/h/" + local, {})
        require(a.keys() == b.keys(), local)
        for name, left in a.items():
            right = b[name]
            surface = {"abi": left["abi"], "selectors": left["evm"]["methodIdentifiers"]}
            require(surface == {"abi": right["abi"], "selectors": right["evm"]["methodIdentifiers"]}, local + ":" + name)
            contracts[local + ":" + name] = surface
            code = bool(left["evm"]["bytecode"]["object"])
            require(code == bool(right["evm"]["bytecode"]["object"]), name)
            emitted += code
            if name == host and code:
                found = all(s in surface["selectors"] for s in receipt["entry_signatures"])
    require(digest(contracts) == receipt["abi_selector_sha256"], group + ": ABI/selector fingerprint")
    require(emitted == receipt["bytecode_outputs"] and len(contracts) == receipt["contracts"], group + ": outputs")
    if receipt["entry_signatures"]:
        require(found, pkg["entry"])


def validate_interface(folder, entry, tmp):
    model = tmp / "fixture.json"
    case = {"case_id": "probe", "extraction_status": "incomplete", "notes": "Schema probe only.",
            "caller": "U", "users": [], "contracts": ["S"], "facts": [], "path_constraints": [],
            "execution_context": {"frames": [{"id": "entry", "kind": "ENTRY", "target": "S", "source_ref": entry}],
                                  "deployment": {"addresses": {}, "flags": {}, "lists": {}},
                                  "origins": {"facts": [], "constraints": []}}}
    cmd = [sys.executable, "-B", str(folder / "validate_model.py"), str(folder), str(model)]
    model.write_text(json.dumps({"cases": [case]}))
    valid = subprocess.run(cmd, capture_output=True, text=True, check=True)
    require("Checked 1 paths" in valid.stdout, "validator fixture")
    case["execution_context"]["frames"][0]["target"] = "Undeclared"
    model.write_text(json.dumps({"cases": [case]}))
    invalid = subprocess.run(cmd, capture_output=True)
    require(invalid.returncode != 0 and b"Undeclared" in invalid.stderr, "invalid reference accepted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler-dir", type=Path, help="directory containing the pinned solc-<version> binaries")
    args = parser.parse_args()
    manifest = read(HERE / "manifest.json")
    plan_path = HERE / "dispatch_plan.json"
    plan = read(plan_path)
    require(sha(plan_path.read_bytes()) == manifest["dispatch_plan_sha256"], "dispatch fingerprint")
    ids = [f"m{i:02d}" for i in range(1, 13)]
    require([j["package"] for j in plan["jobs"]] == ids == [p["package"] for p in manifest["packages"]], "package IDs")
    require(sum(plan["batches"], []) == ids and not plan["held"], "dispatch batches")
    for name, expected in manifest["tools"].items():
        require(sha((ROOT / name).read_bytes()) == expected, name)
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        terms = tmp / "terms"
        terms.write_text("\n".join(manifest["private_scan_terms"]))
        total = groups = 0
        for job, pkg in zip(plan["jobs"], manifest["packages"], strict=True):
            folder = HERE / job["input"]
            key = folder.name
            require(job["output"] == f"models/{key}_paths.json", key)
            info = read(folder / "scenario.json")
            file, lineno = info["entry"]["source_ref"].rsplit(":", 1)
            require(info["entry"]["source_ref"] == job["entry"] == pkg["entry_ref"], key)
            method = pkg["entry"].split(".")[1]
            require(re.search(r"\bfunction\s+" + method + r"\s*\(", (folder / file).read_text().splitlines()[int(lineno)-1]), key)
            require(job["isolated_validation"] in (folder / "dispatch.txt").read_text(), key)
            require((folder / "brief.md").read_bytes() == (HERE / "inputs/neutral_brief.md").read_bytes(), key)
            require(sha((folder / "brief.md").read_bytes()) == manifest["neutral_brief_sha256"], key)
            require((folder / "validate_model.py").read_bytes() == (SKILL / "scripts/validate_model.py").read_bytes(), key)
            seal = subprocess.check_output([sys.executable, "-B", str(SKILL / "scripts/seal_bundle.py"), str(folder), str(terms)])
            require(json.loads(seal) == pkg["seal"], key + ": seal")
            # Some scenario groups use distinct releases of the same dependency repository.
            pins = {(r["repo"], r["commit"]) for r in pkg["revisions"]}
            bind = {}
            for source in pkg["sources"]:
                name = source["path"]
                require((source["repo"], source["commit"]) in pins, name)
                require(sha((folder / name).read_bytes()) == source["sha256"], name)
                require(not re.search(r"(^|/)(?:tests?|mocks?|scripts?|test_helpers|TestContracts)(?:/|$)",
                                      source["upstream_path"], re.I), name)
                bind[name] = source["original_unit"]
            require(set(bind) == {str(p.relative_to(folder)) for p in folder.rglob("*.sol")}, key + ": source inventory")
            builds = read(folder / "build.json")["groups"]
            require(set(bind) == set().union(*(set(g["units"]) for g in builds.values())), key + ": compilation coverage")
            state = read(folder / "state.json")
            for item in state["addresses"].values():
                require(item["value"] in state["instances"], key)
                evidence = state["evidence"][item["source_ref"].split("/")[-1]]["source_ref"]
                path, line = evidence.rsplit(":", 1)
                require(path in bind and 0 < int(line) <= len((folder / path).read_text().splitlines()), evidence)
            validate_interface(folder, job["entry"], tmp)
            signatures = {sig for receipt in pkg["compile_receipts"] for sig in receipt["entry_signatures"]}
            require(pkg["selected_signature"] in signatures, key + ": selected ABI signature")
            for receipt in pkg["compile_receipts"]:
                if args.compiler_dir:
                    check_build(folder, pkg, receipt["group"], receipt, bind, runpy.run_path(str(folder / "compile_input.py")), args.compiler_dir)
                groups += 1
            total += len(bind)
        print(f"{len(ids)} seals; {total} source records; 12 positive and 12 negative validator probes passed.")
        print(f"{groups} original and neutral builds recompiled." if args.compiler_dir else f"{groups} archived paired compilation receipts.")
if __name__ == "__main__":
    main()
