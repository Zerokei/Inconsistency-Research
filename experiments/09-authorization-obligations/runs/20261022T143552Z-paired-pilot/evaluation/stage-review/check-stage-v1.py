"""Synthetic stage-integrity fixtures; never reads real model artifacts.

Only the final fixture summary is persisted inside the research run. All
synthetic requests and responses live in a temporary directory and are deleted.
"""
import contextlib
import argparse
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile

RUN = Path(__file__).resolve().parents[2]
TOOLS = RUN / "tools"
sys.path.insert(0, str(TOOLS))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage = load("stage_checked", TOOLS / "prepare_study_stage_v1.py")
aggregate = load("aggregate_checked", TOOLS / "aggregate_v2.py")
checks = []


def expect_rejection(label, function, message):
    try:
        function()
    except ValueError as error:
        if message not in str(error):
            raise AssertionError((label, str(error), message))
        checks.append({"check": label, "passed": True, "rejected_as": str(error)})
    else:
        raise AssertionError(label + " was accepted")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='fixture-results.v1.json')
    args = parser.parse_args()
    if Path(args.output).name != args.output:
        raise ValueError('output must be a plain fixture report filename')
    with tempfile.TemporaryDirectory(prefix="ac09-stage-synthetic-") as temporary:
        fixture_root = Path(temporary).resolve()
        fixture_run = fixture_root / "run"
        fixture_run.mkdir()
        stage.ROOT, stage.RUN = fixture_root, fixture_run
        # Fixture tools are inert text files, never run as source builders.
        for name in ["build_input_v7.py", "detect.py", "aggregate_v2.py", "with_context_v2.py", "prepare_study_stage_v1.py"]:
            path = fixture_run / "tools" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("# inert synthetic fixture " + name + "\n")
        stage.__file__ = str(fixture_run / "tools/prepare_study_stage_v1.py")
        builder_hash = stage.sha((fixture_run / "tools/build_input_v7.py").read_bytes())
        role_path = fixture_run / 'protocol/source-roles.v1.json'
        save(role_path, {'schema_version': 'source-roles.v1', 'status': 'frozen', 'entries': []})
        role_raw = role_path.read_bytes()
        stage.SOURCE_ROLES_SHA256 = stage.sha(role_raw)
        body = "BEGIN SOURCE unit_001.sol\n0001 | contract Example {}\nEND SOURCE\n"
        body_hash = stage.sha(body)
        identifier = "input-" + body_hash[:20]
        source_path = fixture_run / "inputs" / identifier / "source.txt"
        source_path.parent.mkdir(parents=True)
        source_path.write_text(body)
        origin = {"input_id": identifier, "source_root": "run/sources/example", "builder_version": "v7",
                  "builder_sha256": builder_hash, "prompt_sha256": body_hash, "prompt_chars": len(body),
                  "source_file_count": 1, "maximum_prompt_chars": 1500000, "within_size_limit": True,
                  'source_role_qualification_manifest': {'path': str(role_path.relative_to(fixture_root)), 'sha256': stage.SOURCE_ROLES_SHA256}}
        origin_path = source_path.parent / "origin-v7-fixture.json"
        save(origin_path, origin)
        source = {"input_id": identifier, "source_root": origin["source_root"], "origin_manifest": str(origin_path.relative_to(fixture_root)),
                  "origin_sha256": stage.sha(origin_path.read_bytes()), "prompt_sha256": body_hash,
                  "prompt_chars": len(body), "source_file_count": 1, "input_diagnostics": {"within_size_limit": True}}
        case = {"case_id": "case-a", "project": "Example", "family": "example", "split": "development", "cohort": "primary",
                "eligibility": "verified_buggy_only", "detection_selected": True, "sources": {"buggy": source, "fixed": None}}
        other = copy.deepcopy(case)
        other.update(case_id="case-b", project="Other", family="other", split="validation")
        canonical = {"cases": [{k: c[k] for k in ["case_id", "family", "split"]} for c in [case, other]]}

        # 1. Global split and canonical-label guards operate before stage filter.
        expect_rejection("cross_split_input_rejected_before_filter", lambda: stage.validate_registry({"cases": [case, other]}, canonical), "input crosses")
        alias = copy.deepcopy(other)
        alias['sources']['buggy']['input_id'] = 'input-' + 'f' * 20
        expect_rejection("cross_split_same_hash_under_different_ids_rejected", lambda: stage.validate_registry({"cases": [case, alias]}, canonical), "input hash crosses")
        mismatched = copy.deepcopy(case)
        mismatched["family"] = "old-alias"
        expect_rejection("stale_canonical_family_rejected", lambda: stage.validate_registry({"cases": [mismatched]}, canonical), "canonical family split")

        # 2. A contextual wrapper may have a different outer builder version.
        context_path = fixture_run / "protocol/context.txt"
        context_path.parent.mkdir(parents=True, exist_ok=True)
        context_path.write_text("Same neutral historical environment.\n")
        contextual_body = "BEGIN EVALUATION ENVIRONMENT\n" + context_path.read_text() + "END EVALUATION ENVIRONMENT\n\n" + body
        contextual_hash = stage.sha(contextual_body)
        contextual_id = "input-" + contextual_hash[:20]
        contextual_source = fixture_run / "inputs" / contextual_id / "source.txt"
        contextual_source.parent.mkdir(parents=True)
        contextual_source.write_text(contextual_body)
        wrapper = {**origin, "builder_version": "context-v2", "base_builder_version": "v7", "base_builder_sha256": builder_hash,
                   "input_id": contextual_id, "prompt_sha256": contextual_hash, "prompt_chars": len(contextual_body),
                   "parent_input_id": identifier, "parent_origin_manifest": str(origin_path.relative_to(fixture_root)),
                   "parent_origin_sha256": stage.sha(origin_path.read_bytes()), "context_path": str(context_path.relative_to(fixture_root)),
                   "context_sha256": stage.sha(context_path.read_bytes()), "context_builder_version": "v2",
                   "context_builder_sha256": stage.sha((fixture_run / "tools/with_context_v2.py").read_bytes())}
        wrapper_path = contextual_source.parent / "origin-context-fixture.json"
        save(wrapper_path, wrapper)
        context_binding = {**source, "input_id": contextual_id, "prompt_sha256": contextual_hash, "prompt_chars": len(contextual_body),
                           "origin_manifest": str(wrapper_path.relative_to(fixture_root)), "origin_sha256": stage.sha(wrapper_path.read_bytes())}
        stage.validate_source(context_binding, "v7", builder_hash)
        checks.append({"check": "context_wrapper_resolves_v7_parent_despite_outer_version", "passed": True})
        altered = copy.deepcopy(wrapper)
        altered["parent_origin_sha256"] = "0" * 64
        save(wrapper_path, altered)
        bad_binding = {**context_binding, "origin_sha256": stage.sha(wrapper_path.read_bytes())}
        expect_rejection("changed_context_parent_hash_rejected", lambda: stage.validate_source(bad_binding, "v7", builder_hash), "parent origin hash")
        save(wrapper_path, wrapper)
        expect_rejection("wrong_base_builder_rejected", lambda: stage.validate_source(source, "v7", "0" * 64), "different source builder")
        role_path.write_text('changed synthetic policy')
        expect_rejection('changed_source_role_sidecar_rejected', lambda: stage.validate_source(source, 'v7', builder_hash), 'sidecar hash changed')
        role_path.write_bytes(role_raw)

        # 3. Blind reuse checks actual bodies, IDs and saved output integrity.
        request_id = "synthetic-reuse-001"
        request_path = fixture_run / "requests" / (request_id + ".json")
        instructions = "Synthetic common instructions."
        request = {"request_id": request_id, "phase": "development", "arm": "baseline", "model": "gpt-6-astra",
                   "reasoning_effort": "medium", "tools": False, "prompt": body, "prompt_sha256": body_hash,
                   "instructions": instructions, "instructions_sha256": stage.sha(instructions),
                   "schema_sha256": stage.sha(json.dumps(stage.schema(), sort_keys=True)), "input_path": str(source_path.relative_to(fixture_root))}
        save(request_path, request)
        entry = {"request_id": request_id, "input_id": identifier, "arm": "baseline", "split": "development", "request_path": str(request_path.relative_to(fixture_root))}
        save(request_path, {**request, 'schema_sha256': '0' * 64})
        expect_rejection("reuse_changed_schema_hash_rejected", lambda: stage.validate_reuse(entry, identifier, "baseline", source_path, instructions), "output schema hash")
        save(request_path, request)
        changed_request = {**request, "prompt": body + "altered but stale hash"}
        save(request_path, changed_request)
        expect_rejection("reuse_actual_prompt_tamper_rejected", lambda: stage.validate_reuse(entry, identifier, "baseline", source_path, instructions), "body differs")
        save(request_path, {**request, "arm": "obligations"})
        expect_rejection("reuse_arm_spoof_rejected", lambda: stage.validate_reuse(entry, identifier, "baseline", source_path, instructions), "identity/arm/phase")
        save(request_path, request)
        destination = fixture_run / "results/raw" / request_id
        parsed = {"status": "completed", "scope_summary": "synthetic", "findings": [], "uncertainties": [], "coverage_limits": []}
        save(destination / "output.txt", parsed)
        save(destination / "parsed.json", parsed)
        metadata = {"request_id": request_id, "request_sha256": stage.sha(request_path.read_bytes()), "phase": "development", "arm": "baseline",
                    "model": "gpt-6-astra", "reasoning_effort": "medium", "status": "ok", "model_status": "completed", "errors": [],
                    "tool_events": [], "usage": {"output_tokens": 1}, "output_sha256": stage.sha((destination / "output.txt").read_bytes())}
        save(destination / "metadata.json", metadata)
        stage.validate_reuse(entry, identifier, "baseline", source_path, instructions)
        checks.append({"check": "unchanged_completed_reuse_verified_blind", "passed": True})
        (destination / "output.txt").write_text("changed synthetic bytes")
        expect_rejection("reuse_saved_output_tamper_rejected", lambda: stage.validate_reuse(entry, identifier, "baseline", source_path, instructions), "output hash changed")
        (destination / "output.txt").unlink()
        (destination / "parsed.json").unlink()
        failed = {**metadata, "status": "failed", "errors": ["synthetic timeout"]}
        failed.pop("output_sha256")
        save(destination / "metadata.json", failed)
        _, check = stage.validate_reuse(entry, identifier, "baseline", source_path, instructions)
        assert check["status"] == "failed"
        checks.append({"check": "failed_terminal_reuse_retained_without_retry", "passed": True})

        # 4. Stage input deduplication preserves target-level planned denominators.
        second_target = copy.deepcopy(case)
        second_target["case_id"] = "case-a-second-target"
        study = {"cases": [case, second_target]}
        study_path = fixture_run / "study.json"
        save(study_path, study)
        save(fixture_run / "protocol/family-split.v2.json", {"cases": [{k: c[k] for k in ["case_id", "family", "split"]} for c in study["cases"]]})
        for path, content in [(fixture_run / "prompts/common-v1.txt", instructions), (fixture_run / "prompts/obligations-v1.txt", "Synthetic obligations."),
                              (fixture_run / "protocol/scoring-v1.md", "Synthetic scoring stub.")]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        def fake_prepare(request_id, path, arm, phase, obligations_version):
            saved = fixture_run / "requests" / (request_id + ".json")
            save(saved, {"request_id": request_id, "input_id": identifier, "arm": arm, "phase": phase})
            return saved
        stage.prepare = fake_prepare
        old_argv = sys.argv
        sys.argv = ["prepare", str(study_path), "--split", "development", "--prefix", "synthetic-stage"]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                stage.main()
        finally:
            sys.argv = old_argv
        frozen = json.loads((fixture_run / "protocol/synthetic-stage.freeze.json").read_text())
        assert len(frozen["cases"]) == 2 and len(frozen["final_requests"]) == 2
        assert str(role_path.relative_to(fixture_root)) in frozen['frozen_files']
        assert all(len(item["targets"]) == 2 for item in frozen["final_requests"])
        scored = aggregate.evaluate(frozen, [], [], {})
        assert len(scored["target_rows"]) == 4
        assert all(row["planned_targets"] == 2 and row["buggy_target_adjudication_coverage"]["numerator"] == 0 for row in scored["summaries"])
        checks.append({"check": "same_input_two_targets_only_two_arms_and_missing_outputs_keep_planned_denominator", "passed": True})

    report = {"schema_version": "stage-integrity-fixtures.v1", "all_passed": True, "fixture_groups": 4, "assertion_checks": len(checks),
              "detector_outputs_accessed": False, "validation_outputs_accessed": False, "model_invoked": False,
              "synthetic_responses_location": "Temporary directory only, automatically deleted; no synthetic output in the actual run results/raw.",
              "script": str((TOOLS / "prepare_study_stage_v1.py").relative_to(RUN)),
              "script_sha256": stage.sha((TOOLS / "prepare_study_stage_v1.py").read_bytes()), "checks": checks,
              "reviewer": "assistant; no human review claimed"}
    path = Path(__file__).with_name(args.output)
    with path.open("x") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ["all_passed", "fixture_groups", "assertion_checks", "script_sha256"]}))


if __name__ == "__main__":
    main()
