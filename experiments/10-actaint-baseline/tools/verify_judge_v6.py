"""Read-only v6 artifact checks. Does not launch Codex, Docker, or model inference."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import llm_judge_v6 as judge


def verify(prepared: Path | None = None) -> dict:
    checks = []

    def check(name, function):
        try:
            detail = function()
            checks.append({"name": name, "passed": True, "detail": detail})
        except Exception as error:
            checks.append({"name": name, "passed": False, "error": str(error)})

    def frozen_history():
        before = judge.read_json(judge.EXPERIMENT / "results/integration/llm-judge-v6-frozen-before.json")
        for relative, sha in before["files_sha256"].items():
            judge.require(judge.digest(judge.EXPERIMENT / relative) == sha,
                          f"Historical artifact changed: {relative}")
        return {"unchanged_files": len(before["files_sha256"])}

    check("frozen_v1_v5_history", frozen_history)

    def configuration():
        protocol = judge.read_json(judge.PROTOCOL)
        manifest = judge.read_json(judge.EXPERIMENT / "manifest.json")
        judge.require(protocol["default_model"] == judge.DEFAULT_MODEL == "gpt-6-astra", "Judge model mismatch")
        judge.require(protocol["reasoning_effort"] == "high", "Judge reasoning effort mismatch")
        judge.require(manifest["evaluation"]["judge_entrypoint"] == "tools/llm_judge_v6.py", "Active entrypoint mismatch")
        judge.require(manifest["model"]["model_id"] == "gpt-6-luna", "Frozen detector model changed")
        return {"judge": judge.DEFAULT_MODEL, "reasoning_effort": "high", "detector": "gpt-6-luna"}

    check("model_and_entrypoint_configuration", configuration)
    check("legacy_rubric_bytes_and_adapters", lambda: judge.verify_legacy_reuse(judge.PROMPTS))

    def schema_contracts():
        def walk(node):
            if node.get("type") == "object":
                judge.require(node.get("additionalProperties") is False, "Schema permits unexpected fields")
                judge.require(set(node["required"]) == set(node["properties"]), "Schema has optional keys")
                for child in node["properties"].values():
                    walk(child)
            elif node.get("type") == "array":
                walk(node["items"])
        for stage in judge.STAGES:
            schema = judge.read_json(judge.SCHEMAS / f"{stage}.json")
            judge.require(schema["type"] == "object", "Stage schema must be an object")
            walk(schema)
        return {"schemas": len(judge.STAGES)}

    check("stage_json_schemas", schema_contracts)

    def active_input():
        manifest = judge.read_json(judge.EXPERIMENT / "manifest.json")
        path = prepared or judge.EXPERIMENT / manifest["evaluation"]["judge_prepared_input"]
        bundle = judge.verify_prepared(path)
        return {"prepared": str(path), "case_id": bundle["case_id"],
                "reference_quality": bundle["reference_quality"], "model_calls": 0}

    check("active_prepared_snapshot", active_input)

    def source_card_provenance():
        folder = judge.EXPERIMENT / "evaluation/reference-cards"
        card = judge.read_json(folder / "ercdda-v1.json")
        provenance = judge.read_json(folder / "ercdda-v1.provenance.json")
        document = card["evidence_documents"][0]
        judge.require(document["sha256"] == provenance["document_sha256"], "Original-report excerpt hash mismatch")
        judge.require(provenance["human_review_performed"] is False, "Agent reference card must not claim human labels")
        judge.require(card["cards"][0]["review_type"] == "agent_source_review", "Reference-card review type changed")
        return {"source_url": provenance["source_url"], "capture": provenance["captured_scope"]}

    check("independent_reference_card_provenance", source_card_provenance)
    return {"schema_version": 1, "protocol_id": judge.PROTOCOL_ID,
            "passed": all(row["passed"] for row in checks), "model_calls": 0,
            "scope": "artifact integrity only; semantic Judge accuracy has not been measured",
            "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", type=Path)
    result = verify(parser.parse_args().prepared)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
