"""Coordinator-only source-anchored probes and immutable package checks."""

from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "372-q1-minimal-auth-graph"
SKILL = HERE.parents[1] / ".agents/skills/q1-blind-formalize"
sys.path.insert(0, str(ENGINE))
from q1_graph.loader import run_case_dict


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def test_reseal_r2_and_verify_parent_pins(tmp_path):
    parent = read(HERE / "manifest.json")
    actual = read(HERE / "manifest_r2.json")
    assert digest(HERE / "manifest.json") == actual["parent_manifest_sha256"]
    assert actual["parent_models"] == {p.name: digest(p) for p in (HERE / "models").glob("*.json")}
    assert actual["parent_results"] == {p.name: digest(p) for p in (HERE / "results").glob("*.json")}
    assert actual["brief_sha256"] == digest(HERE / "inputs/neutral_brief_r2.md")
    assert actual["brief_sha256"] == digest(SKILL / "references/neutral-brief.md")
    assert actual["dispatch_plan_sha256"] == digest(HERE / "dispatch_plan_r2.json")
    terms = tmp_path / "terms"
    terms.write_text("\n".join(parent["private_scan_terms"]))
    seal = runpy.run_path(str(SKILL / "scripts/seal_bundle.py"))["seal"]
    jobs = read(HERE / "dispatch_plan_r2.json")["jobs"]
    assert {j["package"] for j in jobs} == {"m02", "m05", "m06", "m10"} and len(jobs) == 4
    for job in jobs:
        key = job["package"]
        folder = HERE / job["input"]
        assert job["output"] == f"models_r2/{key}_paths.json"
        assert job["isolated_validation"] in (folder / "dispatch.txt").read_text()
        assert seal(folder, terms) == actual["seals"][key]
        assert digest(folder / "brief.md") == actual["brief_sha256"]
        for name in ("validate_model.py", "use_receipt.py"):
            assert digest(folder / name) == digest(SKILL / "scripts" / name)
        original = HERE / "inputs" / key
        for p in original.rglob("*"):
            if p.is_file() and p.name not in ("brief.md", "validate_model.py", "field_contract.json"):
                assert digest(folder / p.relative_to(original)) == digest(p)


@pytest.mark.parametrize("key,form,maximum,locations", [
    ("m10", "allowance", False, ("U001:72", "U001:77", "U001:80", "U001:100-101", "U001:78")),
    ("m10", "allowance", True, ("U001:72", "U001:76", "U001:80", "U001:100-101", None)),
    ("m06", "manager", False, ("U001:951", "U001:961", "U001:989", "U013:162-171", None)),
    ("m02", "item", False, ("U001:309", "U053:292-295", "U001:371", "U053:188-197", None)),
    ("m02", "collection", False, ("U001:309", "U053:292-295", "U001:371", "U053:211-216", None)),
])
def test_bound_use_against_pinned_sources(key, form, maximum, locations, tmp_path):
    # These are hand-checked positive domain controls, independent of future R2 outputs.
    vectors = runpy.run_path(str(ENGINE / "tests/test_delegation.py"))
    c = vectors["example"](form, maximum=maximum)
    old = ["Unit.sol:1", "Unit.sol:2", "Unit.sol:3", "Unit.sol:4", "Unit.sol:5", "Unit.sol:6"]
    new = [*locations, "U001:309-321"]
    for before, value in zip(old, new):
        if value:
            unit, span = value.split(":")
            c = json.loads(json.dumps(c).replace(before, f"src/{unit}.sol:{span}"))
    material = json.dumps(c).replace("Item_Owed", "Item_TokensOwed0").replace('"Owed"', '"TokensOwed0"')
    material = material.replace("Unit.grant", {"m02": "Unit.positionsOperator" if form == "item" else "Unit.operatorApprovals",
                                               "m06": "Unit.isAllowed", "m10": "Unit.allowance"}[key])
    c = json.loads(material)
    folder = HERE / "inputs_r2" / key
    model = tmp_path / "case.json"
    model.write_text(json.dumps({"cases": [c]}))
    cmd = [sys.executable, "-IBS", str(folder / "validate_model.py"), str(folder), str(model)]
    assert subprocess.check_output(cmd, text=True) == "Checked 1 paths\n"
    assert run_case_dict(c).report.verdict == "SUSPICIOUS"
    index = vectors["confirmed"](c)
    assert run_case_dict(c, verified_uses=index).report.verdict == "SAFE"
    c["use_proofs"]["receipt"]["use"]["version"] = "Changed"
    model.write_text(json.dumps({"cases": [c]}))
    assert subprocess.run(cmd, capture_output=True).returncode != 0
    assert run_case_dict(c, verified_uses=index).report.verdict == "SUSPICIOUS"


def test_m05_all_four_frozen_paths_now_reachable_and_uncovered(tmp_path):
    folder = HERE / "inputs_r2/m05"
    model = HERE / "models/m05_paths.json"
    cmd = [sys.executable, "-IBS", str(folder / "validate_model.py"), str(folder), str(model)]
    assert subprocess.check_output(cmd, text=True) == "Checked 4 paths\n"
    bad = read(model)
    bad["cases"][0]["caller_code_domain"] = "other"
    invalid = tmp_path / "case.json"
    invalid.write_text(json.dumps(bad))
    assert subprocess.run([*cmd[:-1], str(invalid)], capture_output=True).returncode != 0
    cases = read(model)["cases"]
    assert len(cases) == 4 and all(run_case_dict(c).report.verdict == "SUSPICIOUS" for c in cases)


def test_transfer_approval_cannot_be_reused_for_owner_only_claim():
    src = HERE / "inputs/m09/src"
    assert "request.owner != msg.sender" in (src / "U035.sol").read_text().splitlines()[466]
    vectors = runpy.run_path(str(ENGINE / "tests/test_delegation.py"))
    case = vectors["example"]("collection")
    case["execution_context"]["frames"][0]["source_ref"] = "src/U017.sol:284"
    proof = case["use_proofs"]["receipt"]
    for part in ("item", "check", "use"):
        proof[part]["operation_ref"] = "src/U001.sol:218"
    assert run_case_dict(case, verified_uses=vectors["confirmed"](case)).report.verdict == "SUSPICIOUS"
