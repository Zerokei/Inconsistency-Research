"""Offline, append-only recovery of the second screened case in pilot v3.

This utility verifies the sealed run and the exact recorded source-read evidence,
then replays the existing stage cache through the frozen v9 evaluator. Its ask
callback is cache-only: a miss is fatal and can never instantiate a model or
source-reading client.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile
from typing import Any

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
REPO = EXPERIMENT.parents[1]
RUN_DEFAULT = EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v3"
SEAL_DEFAULT = EXPERIMENT / "results/judge-cost-pilot-v3-finalization/stopped-run-seal.json"
REVIEW_DEFAULT = EXPERIMENT / "results/judge-cost-pilot-v3-finalization/second-screen-review.json"
OUTPUT_DEFAULT = EXPERIMENT / "results/search-fix-v1/offline-case-recovery"
SAMPLE = "sample-213c65db8aa8a3546304"
STAGE_KEY = "screen:811549af666d7af9e828e4a7a3f6e3cf876d8d1ee6d549e0d7d45e813f0a75a0"
ATT_PROTOCOL = "actaint-screen-offline-cache-recovery-v1"
RECOVERY_PROTOCOL = "actaint-single-case-offline-v9-cache-replay-v1"


class RecoveryError(RuntimeError):
    pass


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def canonical_sha(value: Any) -> str:
    return sha_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":")).encode("utf-8"))


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def _load_file_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RecoveryError(f"Could not load frozen module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_v2_runner():
    return _load_file_module("judge_pilot_runner_v2_recovery", TOOLS / "judge_pilot_runner_v2.py")


def verify_stopped_run(run_dir: Path, seal_path: Path) -> dict:
    run_dir = run_dir.resolve(strict=True)
    seal_path = seal_path.resolve(strict=True)
    seal = read_json(seal_path)
    if seal.get("run_path") != str(run_dir) or seal.get("state") != "stopped_search_validation_error_and_token_cap_exceeded" \
            or seal.get("cumulative_cli_started") != 17 or seal.get("cumulative_tokens_known") != 330727 \
            or seal.get("unknown_usage_count") != 1 or seal.get("no_new_model_dispatch_authorized") is not True \
            or seal.get("token_cap_exceeded") is not True:
        raise RecoveryError("v3 run does not match its stopped, no-dispatch seal")
    inventory = seal.get("files_sha256")
    if not isinstance(inventory, dict) or len(inventory) != 865:
        raise RecoveryError("Expected the sealed 865-file v3 run inventory")
    run_rel = run_dir.relative_to(REPO)
    expected_run_files: set[str] = set()
    for rel, expected in inventory.items():
        candidate = (REPO / rel).resolve(strict=True)
        try:
            candidate.relative_to(REPO)
        except ValueError as error:
            raise RecoveryError("Seal path escapes repository") from error
        if candidate.is_symlink() or not candidate.is_file() or sha(candidate) != expected:
            raise RecoveryError(f"Sealed artifact changed: {rel}")
        relpath = Path(rel)
        if relpath.is_relative_to(run_rel):
            expected_run_files.add(relpath.relative_to(run_rel).as_posix())
    actual_run_files = {path.relative_to(run_dir).as_posix() for path in run_dir.rglob("*")
                        if path.is_file() and path.name != ".runner.lock"}
    if actual_run_files != expected_run_files:
        raise RecoveryError("v3 run has missing or unsealed files")
    return {"path": str(run_dir), "seal_path": str(seal_path), "seal_sha256": sha(seal_path),
            "inventory_count": len(inventory), "cumulative_cli_started": 17,
            "cumulative_tokens_known": 330727, "unknown_usage_count": 1,
            "new_model_dispatch_authorized": False}


def _artifact(path: Path, relative_to: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise RecoveryError(f"Missing regular raw artifact: {path}")
    return {"path": path.relative_to(relative_to).as_posix(), "sha256": sha(path),
            "bytes": path.stat().st_size}


def verify_review(review_path: Path, case_dir: Path, run_dir: Path) -> dict:
    review = read_json(review_path)
    expected_identity = {"sample_id": SAMPLE, "attempt": "attempt-002", "call_number": 5,
                         "stage": "screen", "protocol_id": "actaint-screen-local-read-v3"}
    if review.get("decision") != "citations_and_source_integrity_verified_transport_validation_error_only" \
            or review.get("identity") != expected_identity \
            or any(review.get(key) is not True for key in (
                "no_model_calls", "no_container_calls", "no_source_or_historical_artifact_modifications",
                "no_ground_truth_read")):
        raise RecoveryError("Independent second-screen review is not the expected offline attestation")
    for name, ref in review.get("artifacts", {}).items():
        rel = Path(ref["path"])
        target = REPO / rel
        if not target.is_file() or target.is_symlink() or sha(target) != ref.get("sha256") \
                or target.stat().st_size != ref.get("bytes"):
            raise RecoveryError(f"Independent review artifact changed: {name}")
        try:
            target.relative_to(run_dir)
        except ValueError as error:
            raise RecoveryError("Review evidence points outside the sealed run") from error
    case_relative = case_dir.relative_to(run_dir).as_posix()
    return {"path": review_path.resolve().relative_to(REPO).as_posix(),
            "sha256": sha(review_path), "bytes": review_path.stat().st_size,
            "sample_id": SAMPLE, "case_relative_path": case_relative}


def _load_reader_v3(run_dir: Path):
    runner = _load_v2_runner()
    _core, reader, _llm = runner._load_recovery_judge(run_dir)
    expected = run_dir / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py"
    if Path(reader.__file__).resolve() != expected.resolve():
        raise RecoveryError("Screen citation validator is not the frozen run-time v3 module")
    return reader


def _load_transport_v4():
    sys.path.insert(0, str(TOOLS))
    return _load_file_module("judge_codex_transport_v4_recovery", TOOLS / "judge_codex_transport_v4.py")


def validate_screen_call(run_dir: Path, case_dir: Path, review_path: Path,
                         reader=None) -> tuple[dict, dict]:
    attempt = case_dir / "attempts/attempt-002"
    calls = attempt / "calls"
    source_workspace = attempt / "source-workspace"
    named = {
        "meta": calls / "0005.cli-meta.json", "reply": calls / "0005.codex-reply.json",
        "final": calls / "0005.cli-final.txt", "events": calls / "0005.cli-events.jsonl",
        "audit": calls / "0005.source-reads.jsonl", "catalog": source_workspace / "catalog.json",
        "workspace_manifest": source_workspace / "manifest.json", "job": calls / "0005.codex-job.json",
        "prompt": calls / "0005.cli-prompt.txt", "system": calls / "0005.cli-system.txt",
        "stage": calls / "0005.stage.json",
    }
    artifacts = {name: _artifact(path, case_dir) for name, path in named.items()}
    meta, reply = read_json(named["meta"]), read_json(named["reply"])
    stage_record, job = read_json(named["stage"]), read_json(named["job"])
    runtime = run_dir / "runtime"
    schema_path = runtime / "10-actaint-baseline/evaluation/schemas-v9/screen.json"
    prompt_path = runtime / "11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v3.txt"
    protocol_path = runtime / "11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v3.json"
    schema = read_json(schema_path)
    if stage_record != {"stage": "screen", "protocol_id": "actaint-screen-local-read-v3",
                        "prompt_sha256": sha(prompt_path), "schema_sha256": sha(schema_path),
                        "initial_input_chars": stage_record.get("initial_input_chars"),
                        "full_sources_in_initial_input": False} \
            or type(stage_record.get("initial_input_chars")) is not int \
            or stage_record["initial_input_chars"] > 500000:
        raise RecoveryError("Screen stage record is not bound to the frozen v3 prompt/schema")
    schema_meta_sha = sha_bytes(json.dumps(schema, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    if job.get("number") != 5 or job.get("output_schema") != schema \
            or schema_meta_sha != meta.get("schema_sha256"):
        raise RecoveryError("Screen Codex job schema or call number differs")
    messages = job.get("payload", {}).get("messages", [])
    if [row.get("role") for row in messages] != ["system", "user", "assistant"] \
            or any(not isinstance(row.get("content"), str) for row in messages) \
            or messages[0]["content"] != named["system"].read_text(encoding="utf-8") \
            or messages[1]["content"] + "\n\n" + messages[2]["content"] != named["prompt"].read_text(encoding="utf-8"):
        raise RecoveryError("Saved screen prompt/system differs from the exact Codex job")
    if meta.get("number") != 5 or meta.get("stage") != "screen" or meta.get("status") != "failed" \
            or meta.get("error_category") != "mcp_tool_failed" or meta.get("cli_process_started") is not True \
            or meta.get("exit_code") != 0 or meta.get("completed_turns") != 1 or meta.get("failed_turns") != 0 \
            or not isinstance(meta.get("usage"), dict) or reply.get("ok") is not False \
            or reply.get("error_category") != "mcp_tool_failed" or reply.get("usage") != meta.get("usage"):
        raise RecoveryError("Screen metadata/reply no longer matches the recorded completed turn")
    for field in ("transport_errors", "startup_notices", "websocket_fallback_notices",
                  "unexplained_item_errors", "disallowed_activity"):
        if meta.get(field) != []:
            raise RecoveryError(f"Screen contains nonrecoverable transport state: {field}")
    final = read_json(named["final"])
    if final.get("decision") != "insufficient_evidence":
        raise RecoveryError("Expected the exact insufficient_evidence screen response")
    event_rows = [json.loads(line) for line in named["events"].read_text(encoding="utf-8").splitlines() if line.strip()]
    reader = reader or _load_reader_v3(run_dir)
    transport = _load_transport_v4()
    source_rows = reader.verify_source_workspace(source_workspace)
    audit_rows = reader.read_audit(named["audit"])
    recoverable = transport._recoverable_validation_errors(event_rows, named["audit"])
    if not recoverable or len(recoverable) != 1 or recoverable[0].get("tool") != "search_code" \
            or recoverable[0].get("error_code") != "invalid_params":
        raise RecoveryError("Historical search error does not meet the v4 narrow compatibility rule")
    validation = reader.validate_read_screening(final, source_rows, named["audit"])
    if validation.get("decision") != "insufficient_evidence" or len(validation.get("source_evidence", [])) != 5:
        raise RecoveryError("The recorded final response lacks complete source citation validation")
    review_ref = verify_review(review_path, case_dir, run_dir)
    artifacts["review"] = review_ref
    attestation = {
        "schema_version": 1, "protocol_id": ATT_PROTOCOL,
        "status": "validated_offline_screen_recovery", "sample_id": SAMPLE,
        "attempt": "attempt-002", "call_number": 5, "stage": "screen", "stage_key": STAGE_KEY,
        "payload_sha256": STAGE_KEY.split(":", 1)[1], "artifacts": artifacts,
        "runtime_hashes": {"protocol_sha256": sha(protocol_path), "prompt_sha256": sha(prompt_path),
            "schema_file_sha256": sha(schema_path), "schema_canonical_sha256": canonical_sha(schema),
            "screen_validator_runtime_path": "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py",
            "screen_validator_runtime_sha256": sha(run_dir / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py"),
            "transport_v4_source_sha256": sha(TOOLS / "judge_codex_transport_v4.py")},
        "validation": {"passed": True, "source_workspace_verified": True,
            "transport_compatibility_errors": recoverable, "audit_call_count": len(audit_rows),
            "successful_read_lines": sum(row.get("tool") == "read_lines" and row.get("ok") is True
                                          for row in audit_rows),
            "citation_count": len(validation.get("source_evidence", [])),
            "all_citations_inside_successful_read_ranges": True,
            "semantic_adjudication": "not_performed; insufficient_evidence remains pending manual review"},
        "usage": meta["usage"], "raw_cli_status_preserved": meta["status"],
        "raw_transport_reply_status_preserved": reply["error_category"],
        "recovery_claim": "Exact final response is replayable after read/citation verification; failed search call is not relabeled successful.",
        "model_calls": 0, "docker_calls": 0,
    }
    return attestation, final


def verify_cached_rows(case_dir: Path, stage_cache: dict, special_key: str) -> dict:
    stages = stage_cache.get("stages")
    if not isinstance(stages, dict) or special_key not in stages:
        raise RecoveryError("Exact failed screen payload is absent from stage cache")
    effective = {}
    for key, row in stages.items():
        if not isinstance(row, dict) or not isinstance(row.get("stage"), str):
            raise RecoveryError("Malformed cached stage row")
        stage, payload_hash = key.split(":", 1) if ":" in key else ("", "")
        if row["stage"] != stage or row.get("payload_sha256") != payload_hash:
            raise RecoveryError("Cache key and stage identity disagree")
        raw_refs = row.get("raw_artifacts")
        if not isinstance(raw_refs, list) or not raw_refs:
            raise RecoveryError(f"Cached stage has no raw artifact binding: {key}")
        resolved = []
        for ref in raw_refs:
            path = (case_dir / ref["path"]).resolve(strict=True)
            try:
                path.relative_to(case_dir.resolve())
            except ValueError as error:
                raise RecoveryError("Stage cache artifact escapes case directory") from error
            if path.is_symlink() or sha(path) != ref.get("sha256") or path.stat().st_size != ref.get("bytes"):
                raise RecoveryError(f"Cached raw artifact changed: {key}")
            resolved.append({"path": ref["path"], "sha256": ref["sha256"], "bytes": ref["bytes"]})
        if key == special_key:
            if row.get("status") != "failed" or row.get("stage") != "screen":
                raise RecoveryError("Special screen cache row no longer records the original failure")
            effective[key] = {"status": "validated_offline_recovery", "response_sha256": None,
                              "raw_artifacts": resolved}
            continue
        if row.get("status") != "completed" or not isinstance(row.get("response"), dict) \
                or row.get("response_sha256") != canonical_sha(row["response"]):
            raise RecoveryError(f"Non-recoverable cache miss/failed response: {key}")
        final_ref = next((r for r in raw_refs if r["path"].endswith(".cli-final.txt")), None)
        reply_ref = next((r for r in raw_refs if r["path"].endswith(".codex-reply.json")), None)
        if final_ref is None or reply_ref is None:
            raise RecoveryError(f"Cached stage lacks exact raw final/reply: {key}")
        final_json = json.loads((case_dir / final_ref["path"]).read_text(encoding="utf-8"))
        reply = read_json(case_dir / reply_ref["path"])
        if final_json != row["response"] or reply.get("ok") is not True \
                or json.loads(reply.get("content", "null")) != row["response"]:
            raise RecoveryError(f"Cached response differs from original raw final/reply: {key}")
        effective[key] = {"status": "verified_cached_response", "response_sha256": row["response_sha256"],
                          "raw_artifacts": resolved}
    return effective


def _cache_only_ask(stage_cache: dict, special_key: str, special_response: dict,
                    canonical_payload_hash, journal: list[dict]):
    def ask(stage: str, payload: dict) -> dict:
        key = f"{stage}:{canonical_payload_hash(stage, payload)}"
        row = stage_cache.get("stages", {}).get(key)
        if key == special_key:
            if not isinstance(row, dict) or row.get("status") != "failed" or stage != "screen":
                raise RecoveryError(f"Screen recovery key is not the exact recorded failure: {key}")
            response = copy.deepcopy(special_response)
            response_sha = canonical_sha(response)
            origin = "validated exact raw final; compatibility attestation required"
        else:
            if not isinstance(row, dict) or row.get("status") != "completed" \
                    or row.get("response_sha256") != canonical_sha(row.get("response")):
                raise RecoveryError(f"v9 requested uncached stage; inference is forbidden: {key}")
            response = copy.deepcopy(row["response"])
            response_sha = row["response_sha256"]
            origin = "verified stage-cache response"
        journal.append({"sequence": len(journal) + 1, "stage": stage,
            "stage_key": key, "payload_sha256": key.split(":", 1)[1],
            "response_sha256": response_sha, "source": origin, "model_call": False})
        return response
    return ask


def replay_case(run_dir: Path, seal_path: Path, review_path: Path, output_dir: Path) -> dict:
    run_dir = run_dir.resolve(strict=True)
    output_dir = output_dir.resolve()
    if output_dir.exists() or output_dir.is_relative_to(run_dir):
        raise RecoveryError("Recovery output must be new and outside the frozen v3 run")
    run_identity = verify_stopped_run(run_dir, seal_path)
    plan_path = run_dir / "plan.snapshot.json"
    plan = read_json(plan_path)
    package = Path(plan["input_package"]["path"]).resolve(strict=True)
    v2 = _load_v2_runner()
    package_manifest, package_index, _ = v2.package_context(package)
    v2.validate_plan(plan, package, package_index, package_manifest)
    selected = {row["sample_id"]: row for row in v2.selected_rows(plan, package_index)}
    if SAMPLE not in selected:
        raise RecoveryError("Target sample is not selected in the sealed pilot plan")
    prepared, _ = v2.validate_case_input(package, selected[SAMPLE])
    case_dir = run_dir / "cases" / SAMPLE
    if not case_dir.is_dir() or case_dir.is_symlink():
        raise RecoveryError("Target case directory is missing or unsafe")
    stage_cache_path = case_dir / "stage-cache.json"
    stage_cache = read_json(stage_cache_path)
    effective = verify_cached_rows(case_dir, stage_cache, STAGE_KEY)
    core, reader, _llm = v2._load_recovery_judge(run_dir)
    attestation, screen_response = validate_screen_call(run_dir, case_dir, review_path, reader)
    attestation["stage_cache_sha256"] = sha(stage_cache_path)
    attestation["stopped_run_seal_sha256"] = run_identity["seal_sha256"]
    attestation["plan_sha256"] = sha(plan_path)
    attestation["prepared_case_sha256"] = selected[SAMPLE]["prepared_sha256"]
    attestation["review_sha256"] = sha(review_path)

    bundle = _llm.verify_prepared(prepared)
    journal: list[dict] = []
    ask = _cache_only_ask(stage_cache, STAGE_KEY, screen_response,
                          v2.canonical_payload_hash, journal)
    result = core.evaluate(bundle, ask)
    if result.get("errors") or result.get("summary", {}).get("status") == "evaluation_incomplete":
        raise RecoveryError("Frozen v9 replay returned evaluation errors; offline recovery is incomplete")
    used = {row["stage_key"] for row in journal}
    expected = set(stage_cache["stages"])
    if used != expected:
        raise RecoveryError(f"v9 replay stage set differs from cached set; unused={sorted(expected-used)}, extra={sorted(used-expected)}")
    attestation["replayed_stage_keys"] = [row["stage_key"] for row in journal]
    attestation["result_sha256"] = canonical_sha(result)
    attestation["semantic_adjudication"] = "not_performed; screen remains insufficient_evidence pending human review"
    attestation["metrics_note"] = "Derived by frozen v9 from existing report/GT inputs and exact cached responses; no new TP/FP/FN adjudication was made."

    tmp_parent = output_dir.parent
    tmp_parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.tmp-", dir=tmp_parent))
    try:
        case_out = tmp / "case"
        source_out = case_out / "screen-artifacts"
        source_out.mkdir(parents=True)
        copied_refs = {}
        screen_artifacts = attestation["artifacts"]
        source_case_relative = case_dir.relative_to(run_dir).as_posix()
        for name, info in screen_artifacts.items():
            original = REPO / info["path"] if name == "review" else case_dir / info["path"]
            if name == "review":
                original = review_path.resolve(strict=True)
            target = source_out / f"{name}{original.suffix or '.json'}"
            shutil.copyfile(original, target)
            if sha(target) != info["sha256"] or target.stat().st_size != info["bytes"]:
                raise RecoveryError(f"Copied attestation artifact changed: {name}")
            copied_refs[name] = {"path": target.relative_to(tmp).as_posix(),
                                 "sha256": info["sha256"], "bytes": info["bytes"]}
        attestation["artifacts"] = {name: {**ref, "copied_path": copied_refs[name]["path"]}
                                     for name, ref in screen_artifacts.items()}
        attestation_path = case_out / "attestations" / f"screen-{STAGE_KEY.split(':',1)[1]}.json"
        write_new(attestation_path, attestation)
        effective[STAGE_KEY] = {"status": "validated_offline_recovery",
            "response_sha256": canonical_sha(screen_response),
            "response_source": screen_artifacts["final"],
            "compatibility_attestation": {"path": attestation_path.relative_to(tmp).as_posix(),
                "sha256": sha(attestation_path), "protocol_id": ATT_PROTOCOL},
            "raw_artifacts": [screen_artifacts[name] for name in
                              ("meta", "reply", "final", "events", "audit", "catalog", "workspace_manifest",
                               "job", "prompt", "system", "stage", "review")]}
        write_new(case_out / "effective-stage-index.json", {
            "schema_version": 1, "protocol_id": RECOVERY_PROTOCOL, "sample_id": SAMPLE,
            "stopped_run_seal_sha256": run_identity["seal_sha256"],
            "stage_cache_sha256": sha(stage_cache_path), "stages": effective})
        journal_path = case_out / "request-replay.jsonl"
        with journal_path.open("x", encoding="utf-8") as stream:
            for entry in journal:
                stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        result_path = case_out / "result.json"
        write_new(result_path, result)
        _llm.write_queues(case_out, result)
        write_new(tmp / "recovery-manifest.json", {
            "schema_version": 1, "protocol_id": RECOVERY_PROTOCOL, "status": "offline_replay_complete",
            "run": run_identity, "sample_id": SAMPLE, "case_source_path": source_case_relative,
            "plan_sha256": sha(plan_path), "prepared_case_sha256": selected[SAMPLE]["prepared_sha256"],
            "stage_cache_sha256": sha(stage_cache_path), "review_sha256": sha(review_path),
            "attestation": {"path": attestation_path.relative_to(tmp).as_posix(), "sha256": sha(attestation_path)},
            "result": {"path": result_path.relative_to(tmp).as_posix(), "sha256": sha(result_path)},
            "effective_stage_index": {"path": "case/effective-stage-index.json",
                "sha256": sha(case_out / "effective-stage-index.json")},
            "request_replay_journal": {"path": "case/request-replay.jsonl", "sha256": sha(journal_path),
                "stage_requests": len(journal), "model_calls": 0},
            "screen_decision": screen_response["decision"],
            "manual_semantic_adjudication": "pending human review; insufficient_evidence is not converted to TP/FP/FN",
            "ground_truth_metrics": "exact frozen v9 derived output; not manual semantic adjudication",
            "model_calls": 0, "docker_calls": 0})
        os.replace(tmp, output_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"status": "offline_replay_complete", "output": str(output_dir),
            "stage_requests": len(journal), "model_calls": 0, "docker_calls": 0,
            "result_sha256": sha(output_dir / "case/result.json"),
            "attestation_sha256": sha(output_dir / "case/attestations" / f"screen-{STAGE_KEY.split(':',1)[1]}.json")}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=RUN_DEFAULT)
    parser.add_argument("--seal", type=Path, default=SEAL_DEFAULT)
    parser.add_argument("--review", type=Path, default=REVIEW_DEFAULT)
    parser.add_argument("--output", type=Path, default=OUTPUT_DEFAULT)
    args = parser.parse_args(argv)
    result = replay_case(args.run, args.seal, args.review, args.output)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RecoveryError as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
