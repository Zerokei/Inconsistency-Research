"""Cross-check the archive, the live partial reports and their frozen inputs."""
import json
import subprocess
import sys

import pytest
from q1_graph.loader import run_case_dict
from q1_graph.webapp import analyze_payload, build_suite_payload

from archive import BASE, HERE, PACKAGES, SEALS, digest, present, read, summarize
from serve import SUITE, include_evidence_functions


def test_prior_case_payloads_are_preserved():
    suite = read(SUITE)
    base = read(BASE)
    assert suite["cases"][:53] == base["cases"]
    assert suite["case_groups"][:2] == base["case_groups"]
    assert build_suite_payload(SUITE)["cases"][:53] == build_suite_payload(BASE)["cases"]
    ids = [case["case_id"] for case in suite["cases"]]
    assert len(ids) == len(set(ids)) == 67
    assert [len(group["case_ids"]) for group in suite["case_groups"]] == [48, 5, 14]


@pytest.mark.parametrize("package", PACKAGES)
def test_frozen_inputs_and_receipts(package):
    package_root = HERE / "inputs" / package
    model = HERE / "models" / f"r2_{package}_paths.json"
    assert digest(model) == SEALS[package]
    subprocess.run([sys.executable, "-B", str(package_root / "validate_model.py"),
                    str(package_root), str(model)], check=True)
    receipts = read(HERE / "results/round2_results.json")
    suite = read(SUITE)
    group = suite["case_groups"][2]
    rows = {case["case_id"]: case for case in suite["cases"]}
    for original in read(model)["cases"]:
        id_ = f"r2_{package}_{original['case_id']}"
        assert group["original_cases"][id_] == original
        assert rows[id_] == present(original, package, PACKAGES[package][1])
        receipt = receipts[id_]
        actual = summarize(run_case_dict(original).report.to_dict())
        assert actual == {k: receipt[k] for k in actual}
        assert original["extraction_status"] == receipt["extraction_status"] == "incomplete"
        response = analyze_payload(rows[id_])
        assert summarize(response["report"]) == json.loads(json.dumps(actual))
        include_evidence_functions(response)
        v = response["source_view"]["views_v2"]
        assert v["formal"]["has_real_source"] and v["functions"]["has_real_entry"]
        assert len({fn["file"] for fn in v["functions"]["nodes"]}) >= 2


def test_witnesses_and_shields():
    receipts = read(HERE / "results/round2_results.json")
    assert sum(r["verdict"] == "SAFE" for r in receipts.values()) == 6
    assert sum(r["verdict"] == r["reference_verdict"] for r in receipts.values()) == 12
    for id_, receipt in receipts.items():
        edges = {edge["edge_id"]: edge for edge in receipt["checked_edges"]}
        if receipt["package"] == "b01":
            proofs = edges["settle.debitItem"]["proofs"]
            assert any(p["rule"] == "A3_CUSTODY_RELEASE" and p["delivery_edge_id"] == "deliver.sendItem" for p in proofs)
        elif receipt["package"] == "b02":
            assert edges["liquidation.custodyDebit"]["witness"]["reach"] == ["U"]
        elif id_.endswith(("path_a", "path_b")):
            assert any(p["rule"] == "A2_CONSIDERATION_SWAP" for p in edges["transfer.item"]["proofs"])
        else:
            assert edges["transfer.item"]["witness"]["reach"] == ["U"]
            assert "SIGNATURE_TERMS_UNMATCHED" in edges["transfer.item"]["diagnostics"]
