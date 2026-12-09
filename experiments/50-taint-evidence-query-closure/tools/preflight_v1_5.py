#!/usr/bin/env python3
"""Zero-model closed-evidence and citation-policy preflight for v1.5."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

import codex_launcher_v1_1 as launcher
from common50 import EXP_DIR, load_json, relative, sha256_file, write_json
import mcp_server_v1_1 as mcp
import run_model_v1_5 as runner


OUTPUT = EXP_DIR / "results/runner-preflight-v1.5.json"
CONFIG = EXP_DIR / "config/smoke-run-v1.5.json"
MALT_TASK = "taint50-d9f9044057de059a"
TRAIT_TASK = "taint50-750fb3d8ddf512cd"


def query_task(request: dict, selectors: list[str], temp: Path, suffix: str) -> tuple[dict, list[dict]]:
    work = temp / f"workspace-{suffix}"
    work.mkdir()
    runner.base.materialize_workspace(request, work)
    audit = temp / f"tool-audit-{suffix}.jsonl"
    results = temp / f"query-results-{suffix}"
    server = mcp.Server(work, audit, results, EXP_DIR / "tools/query_evidence_v1_3.py")
    response = server.call("audit_principal_bindings", {
        "selectors": selectors,
        "depth": 12,
        "include_candidates": True,
        "limit": 500,
    })
    audits = runner.base.load_audits(audit)
    if response["isError"] or len(audits) != 1:
        raise RuntimeError(f"read-only MCP v1.3 preflight failed for {suffix}")
    return load_json(results / "Q001.json"), audits


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    requests = runner.base.prepare_all(CONFIG)
    by_task = {load_json(path)["task_id"]: (path, load_json(path)) for path in requests}
    malt_path, malt_request = by_task[MALT_TASK]
    _, trait_request = by_task[TRAIT_TASK]

    with tempfile.TemporaryDirectory(prefix="ac50-preflight-v1-5-") as temp_name:
        temp = Path(temp_name)
        malt, malt_audits = query_task(
            malt_request,
            ["Bonding.bondToAccount(address,uint256)", "Bonding.unbond(uint256)"],
            temp,
            "malt",
        )
        trait, _ = query_task(trait_request, ["NukeFund.nuke(uint256)"], temp, "trait")

        malt_sequence = next(
            value for value in malt["symbolic_sequences"]
            if value["first_entry"] == "Bonding.bondToAccount(address,uint256)"
            and value["second_entry"] == "Bonding.unbond(uint256)"
            and value["first_effect_principals"] == ["account"]
        )
        shared_states = {value["state"] for value in malt_sequence["shared_state_writes"]}
        if not {"epochState", "userState"}.issubset(shared_states):
            raise RuntimeError("shared-state closure is incomplete")

        role_alias = next(
            value for value in trait["role_aliases"]
            if value["root_actual"] == "msg.sender"
            and {"owner", "spender"}.issubset(value["formal_roles"])
        )
        if not role_alias["role_separation_witness"] or "S1:L1980" not in role_alias["supporting_source_refs"]:
            raise RuntimeError("role-separation witness is incomplete")

        visible = runner.base._intervals_from_packet(malt_request)
        source_id = next(iter(visible))
        start, end = visible[source_id][0]
        supported = f"{source_id}:L{start}" if start == end else f"{source_id}:L{start}-L{end}"
        parsed = {
            "evidence_obligations": [{"source_refs": [supported, "S999:L1"]}],
            "candidate_assessments": [{"source_refs": [supported, "S999:L1"]}],
            "findings": [],
        }
        normalizations = runner.normalize_array_citations(malt_request, parsed, malt_audits)
        if len(normalizations) != 2 or parsed["candidate_assessments"][0]["source_refs"] != [supported]:
            raise RuntimeError("optional-array citation normalization failed")

    fake_args = [
        "exec", "-c", 'mcp_servers.evidence.command="python"',
        "-c", 'mcp_servers.evidence.args=["server.py"]', "-",
    ]
    effective = launcher.effective_args(fake_args)
    marker = next((value for value in effective if value.startswith("mcp_servers.evidence.enabled_tools=")), None)
    if marker is None or "audit_principal_bindings" not in marker:
        raise RuntimeError("launcher did not inject the evidence allowlist")

    output = {
        "schema_version": "taint-evidence-runner-preflight-v1.5",
        "status": "pass",
        "bindings": {
            "run_config": {"path": relative(CONFIG), "sha256": sha256_file(CONFIG)},
            "malt_request": {"path": relative(malt_path), "sha256": sha256_file(malt_path)},
        },
        "checks": {
            "requests": len(requests),
            "malt_symbolic_sequences": len(malt["symbolic_sequences"]),
            "malt_shared_states": sorted(shared_states),
            "trait_role_separation_refs": role_alias["supporting_source_refs"],
            "citation_normalizations": len(normalizations),
            "launcher_allowlist_injected": True,
            "generic_shell_exposed": False,
            "network_exposed": False,
        },
        "claim_boundary": (
            "This proves deterministic delivery of neutral shared-state and role-separation review evidence, "
            "plus narrow citation normalization. Actual model use and vulnerability judgment remain measurements."
        ),
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["checks"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
