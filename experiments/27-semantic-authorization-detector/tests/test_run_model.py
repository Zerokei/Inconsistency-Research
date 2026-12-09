import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_runner():
    spec = importlib.util.spec_from_file_location("exp27_runner", TOOLS / "run_model.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_triage_requests_are_deterministic_and_neutral():
    runner = load_runner()
    paths = runner.prepare_all_triage()
    assert len(paths) == 6
    config = load(EXP / "config/run-v1.json")
    assert config["model"] == "gpt-6-luna"
    assert config["reasoning_effort"] == "high"
    assert config["tools"] is False
    for path in paths:
        first = path.read_bytes()
        request = load(path)
        assert request["opaque_project_id"] in path.name
        assert request["model_prompt"].startswith("BEGIN NEUTRAL STATIC FACT INPUT")
        assert "datasets/test_cases/" not in request["model_prompt"]
        assert '"case_id"' not in request["model_prompt"]
        assert '"finding_id"' not in request["model_prompt"]
        assert runner.prepare_triage_request(request["opaque_project_id"]).read_bytes() == first


def test_triage_coverage_validator_rejects_omissions_and_hallucinations():
    runner = load_runner()
    path = runner.prepare_all_triage()[0]
    request = load(path)
    payload = load(ROOT / request["input_path"])
    decisions = [
        {
            "entry_ref": ref,
            "decision": "defer",
            "selected_effect_refs": [],
            "authorization_question": "",
            "rationale": "low priority under the supplied facts",
            "uncertainties": [],
        }
        for ref in payload["output_contract"]["required_entry_refs"]
    ]
    parsed = {
        "schema_version": "semantic-triage-wire-v1",
        "status": "completed",
        "opaque_project_id": request["opaque_project_id"],
        "analysis_summary": "coverage fixture",
        "entry_decisions": decisions,
        "project_uncertainties": [],
    }
    runner.validate_triage(request, parsed)
    parsed["entry_decisions"] = parsed["entry_decisions"][:-1]
    try:
        runner.validate_triage(request, parsed)
    except runner.RunnerError as exc:
        assert "coverage mismatch" in str(exc)
    else:
        raise AssertionError("omitted entry was accepted")


def test_triage_v2_sparse_output_validates_complete_input_attestation():
    runner = load_runner()
    project = "project27-1f8d093be98a4e030415"
    path = runner.prepare_triage_v2_request(project)
    request = load(path)
    payload = load(ROOT / request["input_path"])
    first = payload["candidate_queue"][0]
    parsed = {
        "schema_version": "semantic-triage-wire-v2",
        "status": "completed",
        "opaque_project_id": project,
        "analysis_summary": "sparse fixture",
        "coverage_attestation": {
            "catalog_entry_count": len(payload["candidate_queue"]),
            "complete_queue_considered": True,
            "queue_tail_considered": True,
            "omitted_entries_are_not_safe": True,
        },
        "selected_entries": [{
            "entry_ref": first["entry_ref"],
            "selected_effect_refs": [],
            "authorization_question": "fixture",
            "rationale": "fixture",
            "uncertainties": [],
        }],
        "project_uncertainties": [],
    }
    runner.validate_triage_v2(request, parsed)
    over_budget = dict(parsed)
    over_budget["selected_entries"] = [dict(parsed["selected_entries"][0], entry_ref=item["entry_ref"])
                                          for item in payload["candidate_queue"][:25]]
    first_effect = first["reachable_effects"][0]["effect_ref"] if first["reachable_effects"] else None
    if first_effect:
        over_budget["selected_entries"][0]["selected_effect_refs"] = [
            first_effect,
            first_effect,
            "effect-not-reachable",
        ]
    normalized, diagnostic = runner.normalize_triage_v2(request, over_budget)
    assert len(normalized["selected_entries"]) == 24
    assert len(diagnostic["dropped_over_budget_entry_refs"]) == 1
    if first_effect:
        assert normalized["selected_entries"][0]["selected_effect_refs"] == [first_effect]
        assert diagnostic["dropped_duplicate_effect_refs"][first["entry_ref"]] == [first_effect]
        assert diagnostic["dropped_unreachable_effect_refs"][first["entry_ref"]] == ["effect-not-reachable"]
    runner.validate_triage_v2(request, normalized)
    parsed["coverage_attestation"]["queue_tail_considered"] = False
    try:
        runner.validate_triage_v2(request, parsed)
    except runner.RunnerError as exc:
        assert "coverage attestation failed" in str(exc)
    else:
        raise AssertionError("false tail attestation was accepted")


def test_decision_requests_are_neutral_and_require_exact_review_coverage():
    runner = load_runner()
    paths = runner.prepare_all_decisions()
    assert len(paths) == 6
    for path in paths:
        request = load(path)
        assert request["stage"] == "decision-v1"
        assert "datasets/test_cases/" not in request["model_prompt"]
        assert '"case_id"' not in request["model_prompt"]
        payload = load(ROOT / request["input_path"])
        reviews = [
            {
                "entry_ref": item["entry_ref"],
                "disposition": "insufficient_evidence",
                "claim_ids": [],
                "rationale": "fixture",
                "unresolved_facts": ["fixture"],
            }
            for item in payload["entries"]
        ]
        parsed = {
            "schema_version": "semantic-decision-wire-v1",
            "status": "completed",
            "opaque_project_id": request["opaque_project_id"],
            "coverage_attestation": {
                "selected_entry_count": len(payload["entries"]),
                "all_selected_entries_reviewed": True,
                "omitted_entries_are_not_safe": True,
            },
            "entry_reviews": reviews,
            "claims": [],
            "project_uncertainties": [],
            "analysis_summary": "fixture",
        }
        runner.validate_decision(request, parsed)
        parsed["entry_reviews"] = parsed["entry_reviews"][:-1]
        try:
            runner.validate_decision(request, parsed)
        except runner.RunnerError as exc:
            assert "coverage mismatch" in str(exc)
        else:
            raise AssertionError("omitted decision review was accepted")


def test_decision_v11_requests_use_strict_wire_projection_only():
    runner = load_runner()
    paths = runner.prepare_all_decisions_v11()
    assert len(paths) == 6
    for path in paths:
        request = load(path)
        assert request["stage"] == "decision-v1.1"
        assert request["response_schema_path"].endswith("semantic-decision-wire-v1.1.schema.json")
        assert request["model_prompt"].startswith("BEGIN NEUTRAL STATIC DECISION INPUT")


def test_decision_v12_requests_use_supported_strict_subset():
    runner = load_runner()
    paths = runner.prepare_all_decisions_v12()
    assert len(paths) == 6
    for path in paths:
        request = load(path)
        assert request["stage"] == "decision-v1.2"
        assert request["response_schema_path"].endswith("semantic-decision-wire-v1.2.schema.json")
        schema_raw = (ROOT / request["response_schema_path"]).read_text(encoding="utf-8")
        assert '"uniqueItems"' not in schema_raw
        assert '"allOf"' not in schema_raw


def test_decision_v13_request_is_below_transport_limit():
    runner = load_runner()
    paths = runner.prepare_all_decisions_v13()
    assert len(paths) == 1
    request = load(paths[0])
    assert request["stage"] == "decision-v1.3"
    assert len(request["model_prompt"]) < 1_048_576


def test_decision_v2_requests_are_neutral_broad_and_transport_safe():
    runner = load_runner()
    paths = runner.prepare_all_decisions_v2()
    assert len(paths) == 6
    for path in paths:
        request = load(path)
        payload = load(ROOT / request["input_path"])
        assert request["stage"] == "decision-v2"
        assert request["model"] == "gpt-6-luna"
        assert request["reasoning_effort"] == "high"
        assert len(request["model_prompt"]) < 1_040_000
        assert '"case_id"' not in request["model_prompt"]
        assert '"finding_id"' not in request["model_prompt"]
        assert payload["output_contract"]["detector_version"] == "semantic-direct-v2"
        assert payload["output_contract"]["candidate_is_not_confirmed_vulnerability"] is True
        reviews = [
            {
                "entry_ref": item["entry_ref"],
                "disposition": "insufficient_evidence",
                "claim_ids": [],
                "rationale": "fixture",
                "unresolved_facts": ["fixture"],
            }
            for item in payload["entries"]
        ]
        parsed = {
            "schema_version": "semantic-decision-wire-v1",
            "status": "completed",
            "opaque_project_id": request["opaque_project_id"],
            "coverage_attestation": {
                "selected_entry_count": len(payload["entries"]),
                "all_selected_entries_reviewed": True,
                "omitted_entries_are_not_safe": True,
            },
            "entry_reviews": reviews,
            "claims": [],
            "project_uncertainties": [],
            "analysis_summary": "fixture",
        }
        runner.validate_decision(request, parsed)


def test_decision_v2_validator_accepts_supplied_unmaterialized_handles():
    runner = load_runner()
    request_path = EXP / "requests/decision-v2/decision-v2-project27-7504caac2fcdba6cb68c-preturn1.json"
    output_path = EXP / "results/raw/decision-v2-project27-7504caac2fcdba6cb68c-preturn1/output.txt"
    if not output_path.is_file():
        return
    request = load(request_path)
    output = load(output_path)
    payload = load(ROOT / request["input_path"])
    catalog_effects = {row["id"] for row in payload["fact_catalogs"]["effects"]}
    cited_effect = "effect-3bae6088ff954b1a0b02"
    assert cited_effect not in catalog_effects
    assert any(cited_effect in row["selected_effect_refs"] for row in payload["entries"])
    assert any(
        frame["frame_ref"].startswith("call-")
        for claim in output["claims"]
        for frame in claim["execution"]["frames"]
    )
    assert any(
        query.startswith("lifecycle-")
        for claim in output["claims"]
        for query in claim["origin"]["fact_queries"]
    )
    runner.validate_decision(request, output)


def test_decision_v2_validator_accepts_supplied_trace_frame_handles():
    runner = load_runner()
    project = "project27-fce3e78c2fdb9f0b63f4"
    request_path = EXP / f"requests/decision-v2/decision-v2-{project}.json"
    output_path = EXP / f"results/raw/decision-v2-{project}/output.txt"
    if not output_path.is_file():
        return
    request = load(request_path)
    output = load(output_path)
    payload = load(ROOT / request["input_path"])
    supplied_trace_refs = {
        row["trace_ref"] for row in payload["traces"]
    }
    cited_trace_refs = {
        frame["frame_ref"]
        for claim in output["claims"]
        for frame in claim["execution"]["frames"]
        if frame["frame_ref"].startswith("trace27-")
    }
    assert cited_trace_refs
    assert cited_trace_refs <= supplied_trace_refs
    runner.validate_decision(request, output)


def test_decision_v2_validator_rejects_fabricated_nested_evidence_handle():
    runner = load_runner()
    project = "project27-20d73a4477b23829c00b"
    request_path = EXP / f"requests/decision-v2/decision-v2-{project}.json"
    output_path = EXP / f"results/raw/decision-v2-{project}/parsed.json"
    if not output_path.is_file():
        return
    request = load(request_path)
    output = load(output_path)
    fabricated = "lifecycle-9885a812800c9551a3e"
    assert fabricated in json.dumps(output, ensure_ascii=False)
    try:
        runner.validate_decision(request, output)
    except runner.RunnerError as exc:
        assert fabricated in str(exc)
    else:
        raise AssertionError("fabricated nested evidence handle was accepted")

