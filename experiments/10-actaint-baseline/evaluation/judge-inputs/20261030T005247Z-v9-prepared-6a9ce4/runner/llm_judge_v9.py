"""Judge v9: freeze compact case metadata and external reference details."""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import codex_transport_v6 as codex_transport
import llm_judge as legacy
import llm_judge_v6 as v6
from judge_core import require
from judge_core_v9 import (
    PROTOCOL_ID, apply_findings_review, apply_matching_reviews, apply_reviews,
    evaluate, resolve_disagreements,
)
from judge_inputs_v6 import build_identity, export_examples, validate_examples, validate_examples_for_identity
from judge_inputs_v9 import (
    CONTRACT_PATH, HELPER_FILENAME, METADATA_CONTRACT_PATH, METADATA_HELPER_FILENAME,
    capture_references, load_detector_bundle, verify_reference_snapshot,
)

EXPERIMENT = legacy.EXPERIMENT
TOOLS = Path(__file__).resolve().parent
PROMPTS = EXPERIMENT / "evaluation/prompts"
SCHEMAS = EXPERIMENT / "evaluation/schemas-v9"
PROTOCOL = EXPERIMENT / "evaluation/protocol-v9.json"
DEFAULT_EXAMPLES = EXPERIMENT / "evaluation/calibration-examples-v2.json"
DEFAULT_DATASET_MANIFEST = EXPERIMENT.parents[1] / "datasets/manifest.json"
DEFAULT_MODEL = "gpt-6-astra"
STAGES = {"normalize": "normalize-v2.txt", "match": "match-strict-v3.txt",
          "match_lenient": "match-lenient-v3.txt", "align": "align-v1.txt", "screen": "screen-v2.txt"}
PROMPT_AUXILIARY = ("legacy-strict-v1.txt", "legacy-lenient-v1.txt", "legacy-reuse-v4.json")
CODE = ("llm_judge_v9.py", "judge_core_v9.py", "judge_inputs_v9.py",
        "llm_judge_v6.py", "judge_core_v6.py", "judge_inputs_v6.py", "codex_transport_v6.py",
        "llm_judge.py", "judge_core.py", "judge_calibration.py", "codex_transport.py",
        HELPER_FILENAME, METADATA_HELPER_FILENAME)
TASK_FORMULA = "2 * admitted GT + normalize + align + unmatched screens when all GT ready; partial GT: matching only; no admitted GT or no report: zero tasks"
digest, read_json, save, new_directory = legacy.digest, legacy.read_json, legacy.save, legacy.new_directory


def code_sources() -> dict[str, Path]:
    sources = {name: TOOLS / name for name in CODE}
    helper_dir = TOOLS if TOOLS.name == "runner" else TOOLS / "judge_v9_helpers"
    sources[HELPER_FILENAME] = helper_dir / HELPER_FILENAME if (helper_dir / HELPER_FILENAME).is_file() else CONTRACT_PATH
    sources[METADATA_HELPER_FILENAME] = (helper_dir / METADATA_HELPER_FILENAME
        if (helper_dir / METADATA_HELPER_FILENAME).is_file() else METADATA_CONTRACT_PATH)
    return sources


def review_distribution(bundle: dict) -> dict:
    rows = bundle["reference_registry"]
    return {"all_review_statuses": dict(Counter(row["review_status"] for row in rows)),
            "admitted_review_types": dict(Counter(row["review_type"] for row in rows if row["admitted"]))}


def require_portable_output(output: Path | None) -> None:
    if TOOLS.name == "runner" and (TOOLS / HELPER_FILENAME).is_file():
        require(output is not None, "A portable frozen runner requires an explicit --output outside its prepared input")
        require(not output.resolve().is_relative_to(TOOLS.parent.resolve()),
                "Portable output must be outside the immutable prepared input")


def verify_legacy_reuse(prompts: Path) -> None:
    provenance = read_json(prompts / "legacy-reuse-v4.json")
    for rubric in ("strict", "lenient"):
        row = provenance["rubrics"][rubric]
        original = (prompts / row["legacy_rubric_file"]).read_bytes()
        combined = (prompts / row["combined_prompt_file"]).read_bytes()
        require(hashlib.sha256(original).hexdigest() == row["legacy_prompt_sha256"],
                f"Frozen {rubric} rubric changed")
        require(combined.startswith(original), f"Missing complete {rubric} rubric prefix")
        require(hashlib.sha256(combined[len(original):]).hexdigest() == row["interface_adapter_sha256"],
                "v9 adapter changed without new provenance")


def prepare(run: Path, output: Path | None = None, examples: Path | None = None, *,
            dataset_manifest: Path = DEFAULT_DATASET_MANIFEST,
            accepted_review_statuses: list[str], split: str = "test",
            project_id: str | None = None) -> Path:
    require_portable_output(output)
    detector = load_detector_bundle(run)
    bundle, reference_snapshot = capture_references(detector, dataset_manifest, accepted_review_statuses)
    verify_legacy_reuse(PROMPTS)
    bundle["identity"] = build_identity(bundle, reference_snapshot["snapshot_case"],
                                        split=split, project_id=project_id)
    library_path = examples or DEFAULT_EXAMPLES
    example_bytes = library_path.read_bytes()
    library = validate_examples(json.loads(example_bytes))
    validate_examples_for_identity(library, bundle["identity"])
    bundle["calibration"] = {"version": library["version"], "sha256": hashlib.sha256(example_bytes).hexdigest(),
                             "examples": deepcopy(library["examples"])}
    verify_reference_snapshot(bundle, reference_snapshot)
    destination = new_directory("judge-inputs", output, "v9-prepared")
    save(destination / "bundle.json", bundle)
    save(destination / "reference-snapshot.json", reference_snapshot)
    shutil.copyfile(PROTOCOL, destination / "protocol.json")
    (destination / "calibration-examples.json").write_bytes(example_bytes)
    for folder in ("prompts", "schemas", "runner"):
        (destination / folder).mkdir()
    for filename in (*STAGES.values(), *PROMPT_AUXILIARY):
        shutil.copyfile(PROMPTS / filename, destination / "prompts" / filename)
    for stage in STAGES:
        shutil.copyfile(SCHEMAS / f"{stage}.json", destination / "schemas" / f"{stage}.json")
    for filename, path in code_sources().items():
        shutil.copyfile(path, destination / "runner" / filename)
    hashes = {p.relative_to(destination).as_posix(): digest(p)
              for p in sorted(destination.rglob("*")) if p.is_file()}
    save(destination / "prepared.json", {
        "schema_version": 4, "protocol_id": PROTOCOL_ID, "status": "prepared_no_inference",
        "files_sha256": hashes, "model_calls": 0, "case_id": bundle["case_id"],
        "default_model": DEFAULT_MODEL, "default_reasoning_effort": "high",
        "maximum_tasks_without_retries": TASK_FORMULA,
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "identity": bundle["identity"], "gt_readiness": bundle["gt_readiness"],
        "review_distribution": review_distribution(bundle),
        "reference_source": "case.json compact metadata v3; hash-bound external details; frozen snapshot; no fallback",
        "reference_snapshot_sha256": digest(destination / "reference-snapshot.json"),
        "calibration_version": library["version"], "calibration_sha256": hashlib.sha256(example_bytes).hexdigest(),
    })
    verify_prepared(destination)
    return destination


def verify_prepared(prepared: Path) -> dict:
    manifest = read_json(prepared / "prepared.json")
    require(manifest["status"] == "prepared_no_inference" and manifest.get("protocol_id") == PROTOCOL_ID,
            "Use a v9 prepared input; historical inputs are not migrated")
    expected = {"bundle.json", "protocol.json", "reference-snapshot.json", "calibration-examples.json"}
    expected |= {"prompts/" + f for f in (*STAGES.values(), *PROMPT_AUXILIARY)}
    expected |= {f"schemas/{stage}.json" for stage in STAGES}
    expected |= {"runner/" + f for f in CODE}
    require(set(manifest["files_sha256"]) == expected, "Incomplete v9 prepared inventory")
    actual = {p.relative_to(prepared).as_posix() for p in prepared.rglob("*") if p.is_file()}
    require(actual == expected | {"prepared.json"}, "Unexpected file in prepared input")
    for relative, sha in manifest["files_sha256"].items():
        require(digest(prepared / relative) == sha, f"Prepared artifact changed: {relative}")
    for filename, path in code_sources().items():
        require(digest(path) == manifest["files_sha256"]["runner/" + filename],
                "Judge code or reference contract changed; prepare a new versioned input")
    verify_legacy_reuse(prepared / "prompts")
    require(read_json(prepared / "protocol.json")["protocol_id"] == PROTOCOL_ID, "Protocol mismatch")
    bundle = read_json(prepared / "bundle.json")
    library = validate_examples(read_json(prepared / "calibration-examples.json"))
    validate_examples_for_identity(library, bundle["identity"])
    require(bundle["calibration"] == {"version": library["version"],
            "sha256": digest(prepared / "calibration-examples.json"), "examples": library["examples"]},
            "Calibration version/hash/content mismatch")
    require(bundle["identity"] == manifest["identity"], "Identity mismatch")
    require(bundle["gt_readiness"] == manifest["gt_readiness"], "GT readiness mismatch")
    require(review_distribution(bundle) == manifest["review_distribution"], "Review distribution mismatch")
    for source in bundle["sources"]:
        require(hashlib.sha256(source["text"].encode("utf-8")).hexdigest() == source["sha256"],
                "Frozen detector source content/hash mismatch")
    require(digest(prepared / "reference-snapshot.json") == manifest["reference_snapshot_sha256"],
            "Reference snapshot hash mismatch")
    verify_reference_snapshot(bundle, read_json(prepared / "reference-snapshot.json"),
                              helper_dir=prepared / "runner")
    return bundle


class CodexJudge:
    """Schema-constrained, isolated calls with explicit task cap and no retries."""
    def __init__(self, prepared: Path, output: Path, settings: dict):
        self.prepared, self.output, self.settings = prepared, output, settings
        self.attempted = 0
        (output / "calls").mkdir()

    def __call__(self, stage: str, payload: dict) -> dict:
        require(self.attempted < self.settings["max_requests"], "Judge task budget exhausted")
        prompt = (self.prepared / "prompts" / STAGES[stage]).read_text()
        content = json.dumps(payload, ensure_ascii=False, indent=2)
        require(len(prompt) + len(content) <= self.settings["max_input_chars"],
                "Input too long; no silent truncation")
        schema = read_json(self.prepared / "schemas" / f"{stage}.json")
        self.attempted += 1
        number = self.attempted
        prefix = self.output / "calls" / f"{number:04d}"
        request = {"number": number, "output_schema": schema, "payload": {"messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": content},
            {"role": "assistant", "content": "Return exactly the requested JSON object."},
        ]}}
        job = prefix.with_suffix(".codex-job.json")
        save(job, request)
        save(prefix.with_suffix(".stage.json"), {
            "stage": stage, "reference_id": payload.get("reference", {}).get("id"),
            "finding_id": payload.get("finding", {}).get("id"),
            "schema_sha256": digest(self.prepared / "schemas" / f"{stage}.json"),
        })
        with tempfile.TemporaryDirectory(prefix="actaint-judge-v9-") as directory:
            codex_transport.run_job(job, self.settings, Path(directory))
        reply = read_json(prefix.with_suffix(".codex-reply.json"))
        require(reply["ok"], "Judge CLI failed; raw events and errors are retained")
        data = json.loads(reply["content"])
        require(isinstance(data, dict), "Judge response must be a JSON object")
        save(prefix.with_suffix(".parsed.json"), data)
        return data


def write_queues(destination: Path, result: dict) -> None:
    v6.write_queues(destination, result)
    save(destination / "gt-readiness.json", {"case_id": result["case_id"],
         "result_sha256": digest(destination / "result.json"), "gt_readiness": result["gt_readiness"],
         "reference_registry": result["reference_registry"],
         "ready_subset_metrics": result["summary"].get("ready_subset_metrics", {}),
         "withheld_are_detector_errors": False})


def run_prepared(prepared: Path, settings: dict, output: Path | None = None, *, synthetic: bool = False) -> Path:
    prepared = prepared.resolve()
    bundle = verify_prepared(prepared)
    require(min(settings["max_requests"], settings["request_timeout_seconds"], settings["max_input_chars"]) > 0,
            "Judge budgets must be positive")
    require_portable_output(output)
    require(output is None or not output.resolve().is_relative_to(prepared),
            "Evaluation output must be outside the immutable prepared input")
    requires_model = bool(bundle["references"] and bundle["report_blocks"])
    version = None
    if requires_model:
        auth = subprocess.run(["codex", "login", "status"], capture_output=True, text=True)
        require(auth.returncode == 0 and "ChatGPT" in auth.stdout + auth.stderr,
                "Subscription backend requires Codex ChatGPT login")
        version = subprocess.check_output(["codex", "--version"], text=True).strip()
    destination = new_directory("judge-runs", output, "v9-judge")
    shutil.copytree(prepared, destination / "input")
    save(destination / "manifest.json", {
        "schema_version": 5, "protocol_id": PROTOCOL_ID, "backend": "codex_cli_subscription",
        "synthetic": synthetic, "settings": settings, "codex_version": version,
        "prepared_sha256": digest(prepared / "prepared.json"), "identity": bundle["identity"],
        "gt_readiness": bundle["gt_readiness"], "reference_registry": bundle["reference_registry"],
        "output_schema_enforced": True, "reference_snapshot_sha256": digest(prepared / "reference-snapshot.json"),
        "budget_unit": "CLI tasks; internal HTTP attempts not observable", "automatic_retries": 0,
        "harness_is_experimental_factor": True, "model_identity_independently_verified": False,
        "temperature_and_top_p_applied": False, "requires_model": requires_model,
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "calibration": {k: v for k, v in bundle["calibration"].items() if k != "examples"},
    })
    judge = CodexJudge(destination / "input", destination, settings)
    result = evaluate(bundle, judge)
    result["execution"] = {"backend": "codex_cli_subscription", "synthetic": synthetic,
                           "cli_tasks_attempted": judge.attempted, "model": settings["model"],
                           "reasoning_effort": settings["reasoning_effort"]}
    save(destination / "result.json", result)
    write_queues(destination, result)
    usage = {"input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0}
    completed = 0
    for path in sorted((destination / "calls").glob("*.cli-meta.json")):
        record = read_json(path)
        completed += record.get("completed_turns", 0)
        for key in usage:
            usage[key] += record.get("usage", {}).get(key, 0)
    save(destination / "execution.json", {"cli_tasks_attempted": judge.attempted,
         "completed_turns": completed, "usage": usage, "cached_tokens_are_subset_of_input": True,
         "summary": result["summary"]})
    return destination


REVIEW_ACTIONS = {"review": apply_reviews, "review-matches": apply_matching_reviews,
                  "resolve-disagreements": resolve_disagreements, "review-findings": apply_findings_review}


def review_result(evaluation: Path, decisions: Path, output: Path | None = None, *, action: str = "review") -> Path:
    original = read_json(evaluation)
    require(original.get("protocol_id") == PROTOCOL_ID, "Use the historical entrypoint for historical judgments")
    require_portable_output(output)
    require(output is None or not output.resolve().is_relative_to(evaluation.parent.resolve()),
            "Append reviews outside the immutable parent result directory")
    result = REVIEW_ACTIONS[action](original, read_json(decisions))
    result["review_parent"] = {"path": str(evaluation.resolve()), "sha256": digest(evaluation)}
    result["review_execution"] = {"model_calls": 0, "type": action}
    destination = new_directory("judge-reviews", output, "v9-" + action)
    shutil.copyfile(evaluation, destination / "parent-result.json")
    shutil.copyfile(decisions, destination / "human-decisions.json")
    save(destination / "result.json", result)
    write_queues(destination, result)
    return destination


def export_calibration(result: dict, result_sha: str, base: dict, version: str) -> dict:
    require(result.get("protocol_id") == PROTOCOL_ID, "Calibration export requires a v9 result")
    require(result["gt_readiness"]["status"] == "ready", "Resolve GT readiness before calibration export")
    view = deepcopy(result)
    view["protocol_id"] = "actaint-evaluation-v6"
    return export_examples(view, result_sha, base, version)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Freeze canonical GT and exact report/source offline")
    prep.add_argument("--detector-run", required=True, type=Path)
    prep.add_argument("--dataset-manifest", default=DEFAULT_DATASET_MANIFEST, type=Path)
    prep.add_argument("--accepted-review-status", choices=("source_checked", "human_reviewed"), action="append", required=True)
    prep.add_argument("--output", type=Path)
    prep.add_argument("--examples", type=Path)
    prep.add_argument("--split", choices=("test", "development", "calibration"), default="test")
    prep.add_argument("--project-id")
    verify = commands.add_parser("verify", help="Verify a frozen v9 input offline; no model or live dataset")
    verify.add_argument("--prepared", required=True, type=Path)
    run = commands.add_parser("run", help="Run an explicitly budgeted evaluation")
    run.add_argument("--prepared", required=True, type=Path)
    run.add_argument("--model", default=DEFAULT_MODEL)
    run.add_argument("--reasoning-effort", choices=("low", "medium", "high", "xhigh", "max"), default="high")
    run.add_argument("--max-tasks", required=True, type=int)
    run.add_argument("--request-timeout", type=int, default=300)
    run.add_argument("--max-input-chars", type=int, default=500000)
    run.add_argument("--output", type=Path)
    for action in REVIEW_ACTIONS:
        human = commands.add_parser(action, help="Append explicit human decisions offline")
        human.add_argument("--evaluation", required=True, type=Path)
        human.add_argument("--decisions", required=True, type=Path)
        human.add_argument("--output", type=Path)
    export = commands.add_parser("export-examples", help="Export human-resolved independent calibration results")
    export.add_argument("--evaluation", required=True, type=Path)
    export.add_argument("--base-examples", default=DEFAULT_EXAMPLES, type=Path)
    export.add_argument("--version", required=True)
    export.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        destination = prepare(args.detector_run, args.output, args.examples, dataset_manifest=args.dataset_manifest,
                              accepted_review_statuses=args.accepted_review_status, split=args.split, project_id=args.project_id)
    elif args.command == "verify":
        bundle = verify_prepared(args.prepared)
        print(json.dumps({"status": "verified", "case_id": bundle["case_id"], "gt_readiness": bundle["gt_readiness"],
                          "model_calls": 0}, ensure_ascii=False))
        return 0
    elif args.command == "run":
        destination = run_prepared(args.prepared, {"model": args.model, "reasoning_effort": args.reasoning_effort,
            "max_requests": args.max_tasks, "request_timeout_seconds": args.request_timeout,
            "max_input_chars": args.max_input_chars}, args.output)
    elif args.command in REVIEW_ACTIONS:
        destination = review_result(args.evaluation, args.decisions, args.output, action=args.command)
    else:
        require_portable_output(args.output)
        data = export_calibration(read_json(args.evaluation), digest(args.evaluation),
                                  read_json(args.base_examples), args.version)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        destination = args.output.resolve()
    message = {"command": args.command, "output": str(destination)}
    if args.command == "prepare":
        prepared_record = read_json(destination / "prepared.json")
        message.update(gt_readiness=prepared_record["gt_readiness"],
                       review_distribution=prepared_record["review_distribution"], model_calls=0)
    print(json.dumps(message, ensure_ascii=False))
    if args.command == "run":
        return 0 if read_json(destination / "result.json")["summary"]["status"] == "completed" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
