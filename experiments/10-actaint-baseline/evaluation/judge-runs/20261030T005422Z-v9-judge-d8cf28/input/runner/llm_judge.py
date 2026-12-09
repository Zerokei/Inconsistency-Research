"""Versioned experiment-local LLM Judge. prepare is offline; run uses Codex subscription."""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

import codex_transport
from judge_core import apply_reviews, evaluate, require
from judge_calibration import apply_matching_reviews, export_examples, validate_examples


EXPERIMENT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
PROMPTS = EXPERIMENT / "evaluation/prompts"
PROTOCOL = EXPERIMENT / "evaluation/protocol-v5.json"
DEFAULT_EXAMPLES = EXPERIMENT / "evaluation/calibration-examples-v1.json"
STAGES = {"normalize": "normalize-v1.txt", "match": "match-strict-v1.txt",
          "match_lenient": "match-lenient-v1.txt", "screen": "screen-v1.txt"}
PROMPT_AUXILIARY = ("legacy-strict-v1.txt", "legacy-lenient-v1.txt", "legacy-reuse-v2.json")
CODE = ("llm_judge.py", "judge_core.py", "judge_calibration.py", "codex_transport.py")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text())


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def verify_legacy_reuse(prompts: Path) -> None:
    provenance = read_json(prompts / "legacy-reuse-v2.json")
    for rubric in ("strict", "lenient"):
        record = provenance["rubrics"][rubric]
        legacy = (prompts / record["legacy_rubric_file"]).read_bytes()
        combined = (prompts / record["combined_prompt_file"]).read_bytes()
        require(hashlib.sha256(legacy).hexdigest() == record["legacy_prompt_sha256"],
                f"Legacy {rubric} matching rubric changed")
        require(combined.startswith(legacy), f"Matching prompt must retain the entire legacy {rubric} rubric verbatim")
        require(hashlib.sha256(combined[len(legacy):]).hexdigest() == record["interface_adapter_sha256"],
                "Matching interface adapter changed without a new version")


def new_directory(parent: str, requested: Path | None, label: str) -> Path:
    destination = requested or EXPERIMENT / "evaluation" / parent / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-{label}-" + uuid.uuid4().hex[:6]
    )
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    return destination


def load_detector_bundle(run: Path, experiment: Path = EXPERIMENT) -> dict:
    """Use the run's exact source snapshot and the experiment's frozen reference, never live labels."""
    run = run.resolve()
    manifest = read_json(run / "manifest.json")
    result = read_json(run / "output/result.json")
    host = read_json(run / "host-status.json")
    require(manifest["mode"] == result["mode"] == "detect", "Preflight is not a detection result")
    require(host["status"] == result["status"] == "completed" and host["exit_code"] == 0,
            "Failed/incomplete detection cannot be scored as a normal negative")
    require(not result.get("issues"), "Detector issues require resolution before normal scoring")
    snapshot_path = experiment / "evaluation/dataset-manifest.snapshot.json"
    snapshot_hash = digest(snapshot_path)
    require(snapshot_hash == manifest["dataset_manifest_sha256"], "Detector/reference snapshot mismatch")
    snapshot = read_json(snapshot_path)
    case_id = manifest["case_id"]
    registered = next((c for c in snapshot["cases"] if c["case_id"] == case_id), None)
    require(registered is not None and registered["status"] == "classified"
            and registered["directory"] == f"datasets/test_cases/{case_id}",
            "Case must be a classified member of the frozen test_cases snapshot")
    index_path = experiment / "inputs/source-index.json"
    require(digest(index_path) == manifest["source_index_sha256"], "Frozen source index mismatch")
    index = read_json(index_path)
    require(index["dataset_manifest_sha256"] == snapshot_hash, "Source index/reference snapshot mismatch")
    indexed = next(c for c in index["cases"] if c["case_id"] == case_id)
    eligible = {f["path"]: f for f in indexed["source_files"] if f["input_disposition"] == "protocol_source"}
    sources, source_paths = [], set()
    for source in manifest["sources"]:
        require(source["path"] in eligible and source["sha256"] == eligible[source["path"]]["sha256"],
                "Detector source is not an eligible frozen protocol source")
        relative = Path(source["path"]).relative_to(f"datasets/test_cases/{case_id}/buggy")
        path = (run / "input" / relative).resolve()
        path.relative_to((run / "input").resolve())
        require(path not in source_paths and digest(path) == source["sha256"], "Detector source hash mismatch or duplicate")
        source_paths.add(path)
        sources.append({"path": relative.as_posix(), "sha256": source["sha256"], "text": path.read_bytes().decode("utf-8")})
    require(bool(sources), "Missing detector source snapshot")
    require({p.resolve() for p in (run / "input").rglob("*") if p.is_file()} == source_paths,
            "Unregistered files in detector source snapshot")

    blocks = []
    for contract in result["contracts"]:
        taint = contract.get("taint_report", "")
        if taint:
            calls = [c for c in result["calls"] if c["contract"] == contract["contract"] and c["stage"] == "taint"]
            require(len(calls) == 1 and calls[0]["status"] == "completed", "Missing completed Taint response")
            number = calls[0]["number"]
            require(type(number) is int and number > 0, "Invalid detector call number")
            response = read_json(run / "output/calls" / f"{number:04d}.response.json")
            require(response["choices"][0]["message"]["content"] == taint,
                    "Final report differs from saved model response")
            blocks.append({"id": f"B-{len(blocks) + 1}", "contract": contract["contract"],
                           "kind": "taint_final", "text": taint})
        # Upstream directly emits this as a final report, unlike preliminary Sink/static candidates.
        if contract.get("tx_origin_reports"):
            tx = "--Tx.origin Vulnerability--:\n" + "".join(
                f"{{Function: {name}, Explanation: Uses tx.origin as condition.}}\n"
                for name in contract["tx_origin_reports"]
            )
            blocks.append({"id": f"B-{len(blocks) + 1}", "contract": contract["contract"],
                           "kind": "tx_origin_final", "text": tx})
    truth = registered["ground_truth"]
    description = "\n".join(truth[k] for k in ("summary", "reason") if truth.get(k))
    require(bool(description.strip()), "Frozen reference has no vulnerability description")
    return {
        "schema_version": 1, "case_id": case_id, "detector_run_id": manifest["run_id"],
        "report_blocks": blocks, "sources": sources,
        "references": [{"id": registered.get("ref") or case_id, "description": description}],
        "neutral_context": f"Solidity compiler version used by the detector: {manifest['compiler_version']}.",
        "provenance": {
            "detector_run_path": str(run), "detector_manifest_sha256": digest(run / "manifest.json"),
            "detector_result_sha256": digest(run / "output/result.json"),
            "dataset_manifest_sha256": snapshot_hash, "source_index_sha256": digest(index_path),
            "reference_source": "ground_truth.summary and ground_truth.reason in the frozen dataset manifest",
            "reference_snapshot": registered,
            "blind_evaluation": False,
        },
    }


def prepare(run: Path, output: Path | None = None, examples: Path | None = None) -> Path:
    bundle = load_detector_bundle(run)
    verify_legacy_reuse(PROMPTS)
    examples = examples or DEFAULT_EXAMPLES
    example_bytes = examples.read_bytes()
    example_hash = hashlib.sha256(example_bytes).hexdigest()
    library = validate_examples(json.loads(example_bytes))
    bundle["calibration"] = {"version": library["version"], "sha256": example_hash,
                             "examples": deepcopy(library["examples"])}
    destination = new_directory("judge-inputs", output, "prepared")
    save(destination / "bundle.json", bundle)
    shutil.copyfile(PROTOCOL, destination / "protocol.json")
    (destination / "calibration-examples.json").write_bytes(example_bytes)
    (destination / "prompts").mkdir()
    (destination / "runner").mkdir()
    for filename in (*STAGES.values(), *PROMPT_AUXILIARY):
        shutil.copyfile(PROMPTS / filename, destination / "prompts" / filename)
    for filename in CODE:
        shutil.copyfile(TOOLS / filename, destination / "runner" / filename)
    files = {p.relative_to(destination).as_posix(): digest(p)
             for p in sorted(destination.rglob("*")) if p.is_file()}
    save(destination / "prepared.json", {
        "schema_version": 1, "status": "prepared_no_inference", "files_sha256": files,
        "model_calls": 0, "case_id": bundle["case_id"],
        "maximum_tasks_without_retries": "3 + strict-unmatched roots (normalize + strict + lenient + one screen per strict-unmatched root); empty/no-finding cases may use fewer",
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "calibration_version": library["version"], "calibration_sha256": example_hash,
    })
    return destination


def verify_prepared(prepared: Path) -> dict:
    manifest = read_json(prepared / "prepared.json")
    require(manifest["status"] == "prepared_no_inference", "Expected an offline prepared input")
    expected = {"bundle.json", "protocol.json", "calibration-examples.json"} | {"prompts/" + f for f in (*STAGES.values(), *PROMPT_AUXILIARY)} | {"runner/" + f for f in CODE}
    require(set(manifest["files_sha256"]) == expected, "Incomplete prepared artifact inventory")
    require({p.relative_to(prepared).as_posix() for p in prepared.rglob("*") if p.is_file()}
            == expected | {"prepared.json"}, "Unexpected files in prepared input")
    for relative, sha in manifest["files_sha256"].items():
        require(digest(prepared / relative) == sha, f"Prepared artifact changed: {relative}")
    for filename in CODE:
        require(digest(TOOLS / filename) == manifest["files_sha256"]["runner/" + filename],
                "Judge code changed since prepare; create a fresh prepared input")
    verify_legacy_reuse(prepared / "prompts")
    bundle = read_json(prepared / "bundle.json")
    library = validate_examples(read_json(prepared / "calibration-examples.json"))
    require(bundle["calibration"] == {"version": library["version"],
            "sha256": digest(prepared / "calibration-examples.json"), "examples": library["examples"]},
            "Calibration library/version/hash mismatch")
    for source in bundle["sources"]:
        require(hashlib.sha256(source["text"].encode()).hexdigest() == source["sha256"],
                "Prepared source content/hash mismatch")
    return bundle


class CodexJudge:
    """A hard per-evaluation task cap, no auto-retries, with complete raw CLI records."""

    def __init__(self, prepared: Path, output: Path, settings: dict):
        self.prepared, self.output, self.settings = prepared, output, settings
        self.attempted = 0
        (output / "calls").mkdir()

    def __call__(self, stage: str, payload: dict) -> dict:
        require(self.attempted < self.settings["max_requests"], "Judge task budget exhausted")
        prompt = (self.prepared / "prompts" / STAGES[stage]).read_text()
        content = json.dumps(payload, ensure_ascii=False, indent=2)
        require(len(prompt) + len(content) <= self.settings["max_input_chars"],
                "Judge input exceeds configured character limit; no silent truncation")
        self.attempted += 1
        number = self.attempted
        prefix = self.output / "calls" / f"{number:04d}"
        request = {"number": number, "payload": {"messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": content},
            {"role": "assistant", "content": "Return exactly the requested JSON object. No Markdown fences or surrounding commentary."},
        ]}}
        job = prefix.with_suffix(".codex-job.json")
        save(job, request)
        save(prefix.with_suffix(".stage.json"), {"stage": stage, "finding_id": payload.get("finding", {}).get("id"),
             "rubric": "strict" if stage == "match" else "lenient" if stage == "match_lenient" else None})
        with tempfile.TemporaryDirectory(prefix="actaint-judge-") as directory:
            codex_transport.run_job(job, self.settings, Path(directory))
        reply = read_json(prefix.with_suffix(".codex-reply.json"))
        require(reply["ok"], "Judge CLI task failed; inspect preserved CLI events and metadata")
        # Reject malformed/fenced/truncated output without a hidden repair call.
        data = json.loads(reply["content"])
        require(isinstance(data, dict), "Judge response must be a JSON object")
        save(prefix.with_suffix(".parsed.json"), data)
        return data


def run_prepared(prepared: Path, settings: dict, output: Path | None = None, *, synthetic: bool = False) -> Path:
    prepared = prepared.resolve()
    bundle = verify_prepared(prepared)
    require(min(settings["max_requests"], settings["request_timeout_seconds"], settings["max_input_chars"]) > 0,
            "Judge budgets must be positive")
    auth = subprocess.run(["codex", "login", "status"], capture_output=True, text=True)
    require(auth.returncode == 0 and "ChatGPT" in auth.stdout + auth.stderr,
            "Codex must be signed in using ChatGPT for the subscription backend")
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    destination = new_directory("judge-runs", output, "judge")
    shutil.copytree(prepared, destination / "input")
    save(destination / "manifest.json", {
        "schema_version": 2, "protocol_id": "actaint-evaluation-v5", "backend": "codex_cli_subscription",
        "synthetic": synthetic,
        "settings": settings, "codex_version": version, "prepared_sha256": digest(prepared / "prepared.json"),
        "budget_unit": "CLI tasks; internal HTTP attempts are not observable",
        "harness_is_experimental_factor": True, "model_identity_independently_verified": False,
        "temperature_and_top_p_applied": False, "automatic_retries": 0,
        "human_extra_finding_decisions": "not generated by LLM; supplied separately using review",
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "calibration": {k: v for k, v in bundle["calibration"].items() if k != "examples"},
    })
    judge = CodexJudge(destination / "input", destination, settings)
    result = evaluate(bundle, judge)
    result["execution"] = {
        "backend": "codex_cli_subscription", "synthetic": synthetic,
        "cli_tasks_attempted": judge.attempted,
        "model": settings["model"], "reasoning_effort": settings["reasoning_effort"],
    }
    save(destination / "result.json", result)
    write_queues(destination, result)
    usage = {"input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0}
    completed = 0
    for meta in sorted((destination / "calls").glob("*.cli-meta.json")):
        record = read_json(meta)
        completed += record.get("completed_turns", 0)
        for key in usage:
            usage[key] += record.get("usage", {}).get(key, 0)
    save(destination / "execution.json", {
        "cli_tasks_attempted": judge.attempted, "completed_turns": completed, "usage": usage,
        "cached_tokens_are_subset_of_input": True, "summary": result["summary"],
    })
    return destination


def write_queues(destination: Path, result: dict) -> None:
    save(destination / "review-queue.json", {
        "case_id": result["case_id"], "result_sha256": digest(destination / "result.json"),
        "extra_pending_review": [f for f in result["findings"] if f["status"] == "extra_pending_review"],
        "other_unmatched": [f for f in result["findings"] if f["status"] not in {"known_tp", "extra_pending_review"}],
        "matching_disagreements": result.get("disagreements", []),
        "matching_metrics": result.get("matching_metrics", {}),
        "context_location": "result.json#matching_context",
    })
    save(destination / "matching-disagreements.json", {
        "result_sha256": digest(destination / "result.json"),
        "disagreements": result.get("disagreements", []), "metrics": result.get("matching_metrics", {}),
        "matching_errors": [e for e in result["errors"] if e["stage"] in {"normalize", "match", "match_lenient"}],
    })


def review_result(evaluation: Path, decisions: Path, output: Path | None = None) -> Path:
    original = read_json(evaluation)
    review = read_json(decisions)
    require(original.get("protocol_id") in {"actaint-evaluation-v2", "actaint-evaluation-v3", "actaint-evaluation-v4", "actaint-evaluation-v5"},
            "Review requires this judge's result schema")
    result = apply_reviews(original, review)
    result["review_parent"] = {"path": str(evaluation.resolve()), "sha256": digest(evaluation)}
    destination = new_directory("judge-reviews", output, "review")
    shutil.copyfile(evaluation, destination / "parent-result.json")
    shutil.copyfile(decisions, destination / "human-decisions.json")
    save(destination / "result.json", result)
    write_queues(destination, result)
    return destination


def review_matches(evaluation: Path, decisions: Path, output: Path | None = None) -> Path:
    result = apply_matching_reviews(read_json(evaluation), read_json(decisions))
    result["review_parent"] = {"path": str(evaluation.resolve()), "sha256": digest(evaluation)}
    result["review_execution"] = {"model_calls": 0, "type": "human_matching_review"}
    destination = new_directory("judge-reviews", output, "matching-review")
    shutil.copyfile(evaluation, destination / "parent-result.json")
    shutil.copyfile(decisions, destination / "human-matching-decisions.json")
    save(destination / "result.json", result)
    write_queues(destination, result)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Freeze one completed ACTaint result and references; no model calls")
    prep.add_argument("--detector-run", required=True, type=Path)
    prep.add_argument("--output", type=Path)
    prep.add_argument("--examples", type=Path, help="Frozen human-confirmed calibration library; use the same hash across tools")
    run = commands.add_parser("run", help="Run the staged judge using Codex subscription")
    run.add_argument("--prepared", required=True, type=Path)
    run.add_argument("--model", default="gpt-6-luna")
    run.add_argument("--reasoning-effort", choices=("low", "medium", "high", "xhigh", "max"), default="high")
    run.add_argument("--max-tasks", type=int, required=True, help="Explicit total CLI task cap for this judge evaluation")
    run.add_argument("--request-timeout", type=int, default=180)
    run.add_argument("--max-input-chars", type=int, default=500000)
    run.add_argument("--output", type=Path)
    human = commands.add_parser("review", help="Append supplied human judgments into a new result; no model calls")
    human.add_argument("--evaluation", type=Path, required=True, help="Path to a judge or prior review result.json")
    human.add_argument("--decisions", type=Path, required=True)
    human.add_argument("--output", type=Path)
    match_review = commands.add_parser("review-matches", help="Append source-grounded human matching judgments; preserve raw scores")
    match_review.add_argument("--evaluation", type=Path, required=True)
    match_review.add_argument("--decisions", type=Path, required=True)
    match_review.add_argument("--output", type=Path)
    export = commands.add_parser("export-examples", help="Export resolved human matching judgments to a new calibration version")
    export.add_argument("--evaluation", type=Path, required=True)
    export.add_argument("--base-examples", type=Path, default=DEFAULT_EXAMPLES)
    export.add_argument("--version", required=True)
    export.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        destination = prepare(args.detector_run, args.output, args.examples)
    elif args.command == "run":
        destination = run_prepared(args.prepared, {
            "model": args.model, "reasoning_effort": args.reasoning_effort,
            "max_requests": args.max_tasks, "request_timeout_seconds": args.request_timeout,
            "max_input_chars": args.max_input_chars,
        }, args.output)
    elif args.command == "review":
        destination = review_result(args.evaluation, args.decisions, args.output)
    elif args.command == "review-matches":
        destination = review_matches(args.evaluation, args.decisions, args.output)
    else:
        result = read_json(args.evaluation)
        library = export_examples(result, digest(args.evaluation), read_json(args.base_examples), args.version)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x") as stream:
            stream.write(json.dumps(library, ensure_ascii=False, indent=2) + "\n")
        destination = args.output.resolve()
    print(json.dumps({"command": args.command, "output": str(destination)}, ensure_ascii=False))
    if args.command == "run":
        return 0 if read_json(destination / "result.json")["summary"]["status"] == "completed" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
