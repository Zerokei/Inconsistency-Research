"""ACTaint Judge v6: offline preparation/review; explicitly budgeted Codex inference."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import codex_transport_v6 as codex_transport
import llm_judge as legacy
from judge_core import require
from judge_core_v6 import (
    PROTOCOL_ID, apply_findings_review, apply_matching_reviews, apply_reviews,
    evaluate, resolve_disagreements,
)
from judge_inputs_v6 import (
    attach_reference_cards, build_identity, export_examples, reference_card_template,
    validate_examples, validate_examples_for_identity,
)


EXPERIMENT = legacy.EXPERIMENT
TOOLS = Path(__file__).resolve().parent
PROMPTS = EXPERIMENT / "evaluation/prompts"
SCHEMAS = EXPERIMENT / "evaluation/schemas-v6"
PROTOCOL = EXPERIMENT / "evaluation/protocol-v6.json"
DEFAULT_EXAMPLES = EXPERIMENT / "evaluation/calibration-examples-v2.json"
DEFAULT_MODEL = "gpt-6-astra"
STAGES = {"normalize": "normalize-v2.txt", "match": "match-strict-v2.txt",
          "match_lenient": "match-lenient-v2.txt", "align": "align-v1.txt",
          "screen": "screen-v2.txt"}
PROMPT_AUXILIARY = ("legacy-strict-v1.txt", "legacy-lenient-v1.txt", "legacy-reuse-v3.json")
# Include transitive legacy validation/input-loader imports in each frozen runner.
CODE = ("llm_judge_v6.py", "judge_core_v6.py", "judge_inputs_v6.py", "codex_transport_v6.py",
        "llm_judge.py", "judge_core.py", "judge_calibration.py", "codex_transport.py")
TASK_FORMULA = "2 * GT references + normalization + alignment when needed + one screen per unmatched root; empty reports use no tasks; no retries"
digest, read_json, save, new_directory = legacy.digest, legacy.read_json, legacy.save, legacy.new_directory


def verify_legacy_reuse(prompts: Path) -> None:
    provenance = read_json(prompts / "legacy-reuse-v3.json")
    for rubric in ("strict", "lenient"):
        row = provenance["rubrics"][rubric]
        original = (prompts / row["legacy_rubric_file"]).read_bytes()
        combined = (prompts / row["combined_prompt_file"]).read_bytes()
        require(hashlib.sha256(original).hexdigest() == row["legacy_prompt_sha256"],
                f"Frozen {rubric} rubric changed")
        require(combined.startswith(original), f"Missing complete legacy {rubric} prefix")
        require(hashlib.sha256(combined[len(original):]).hexdigest() == row["interface_adapter_sha256"],
                "v6 adapter changed without a new provenance version")


def prepare(run: Path, output: Path | None = None, examples: Path | None = None, *,
            split: str = "test", project_id: str | None = None,
            reference_cards: Path | None = None) -> Path:
    bundle = legacy.load_detector_bundle(run)
    verify_legacy_reuse(PROMPTS)
    bundle["identity"] = build_identity(bundle, bundle["provenance"]["reference_snapshot"],
                                        split=split, project_id=project_id)
    library_path = examples or DEFAULT_EXAMPLES
    example_bytes = library_path.read_bytes()
    library = validate_examples(json.loads(example_bytes))
    validate_examples_for_identity(library, bundle["identity"])
    bundle["calibration"] = {"version": library["version"],
                             "sha256": hashlib.sha256(example_bytes).hexdigest(),
                             "examples": deepcopy(library["examples"])}
    card_document = read_json(reference_cards) if reference_cards else None
    bundle = attach_reference_cards(bundle, card_document,
                                    base_dir=reference_cards.parent if reference_cards else None)
    destination = new_directory("judge-inputs", output, "v6-prepared")
    save(destination / "bundle.json", bundle)
    save(destination / "reference-cards.json", card_document)
    shutil.copyfile(PROTOCOL, destination / "protocol.json")
    (destination / "calibration-examples.json").write_bytes(example_bytes)
    for folder in ("prompts", "schemas", "runner"):
        (destination / folder).mkdir()
    for filename in (*STAGES.values(), *PROMPT_AUXILIARY):
        shutil.copyfile(PROMPTS / filename, destination / "prompts" / filename)
    for stage in STAGES:
        shutil.copyfile(SCHEMAS / f"{stage}.json", destination / "schemas" / f"{stage}.json")
    for filename in CODE:
        shutil.copyfile(TOOLS / filename, destination / "runner" / filename)
    hashes = {p.relative_to(destination).as_posix(): digest(p)
              for p in sorted(destination.rglob("*")) if p.is_file()}
    save(destination / "prepared.json", {
        "schema_version": 2, "protocol_id": PROTOCOL_ID, "status": "prepared_no_inference",
        "files_sha256": hashes, "model_calls": 0, "case_id": bundle["case_id"],
        "default_model": DEFAULT_MODEL, "default_reasoning_effort": "high",
        "maximum_tasks_without_retries": TASK_FORMULA,
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "identity": bundle["identity"], "reference_quality": bundle["reference_quality"],
        "calibration_version": library["version"], "calibration_sha256": digest(library_path),
    })
    return destination


def verify_prepared(prepared: Path) -> dict:
    manifest = read_json(prepared / "prepared.json")
    require(manifest["status"] == "prepared_no_inference" and manifest.get("protocol_id") == PROTOCOL_ID,
            "Use a v6 prepared input; historical v5 inputs remain frozen")
    expected = {"bundle.json", "protocol.json", "calibration-examples.json", "reference-cards.json"}
    expected |= {"prompts/" + f for f in (*STAGES.values(), *PROMPT_AUXILIARY)}
    expected |= {f"schemas/{stage}.json" for stage in STAGES}
    expected |= {"runner/" + f for f in CODE}
    require(set(manifest["files_sha256"]) == expected, "Incomplete v6 prepared inventory")
    require({p.relative_to(prepared).as_posix() for p in prepared.rglob("*") if p.is_file()}
            == expected | {"prepared.json"}, "Unexpected prepared artifact")
    for relative, sha in manifest["files_sha256"].items():
        require(digest(prepared / relative) == sha, f"Prepared artifact changed: {relative}")
    for filename in CODE:
        require(digest(TOOLS / filename) == manifest["files_sha256"]["runner/" + filename],
                "Judge code changed; create a fresh input instead of modifying historical snapshots")
    verify_legacy_reuse(prepared / "prompts")
    require(read_json(prepared / "protocol.json")["protocol_id"] == PROTOCOL_ID, "Protocol mismatch")
    bundle = read_json(prepared / "bundle.json")
    library = validate_examples(read_json(prepared / "calibration-examples.json"))
    validate_examples_for_identity(library, bundle["identity"])
    require(bundle["calibration"] == {"version": library["version"],
            "sha256": digest(prepared / "calibration-examples.json"), "examples": library["examples"]},
            "Calibration version/hash/content mismatch")
    require(bundle["identity"] == manifest["identity"], "Identity mismatch")
    for source in bundle["sources"]:
        require(hashlib.sha256(source["text"].encode()).hexdigest() == source["sha256"],
                "Frozen source content/hash mismatch")
    # Embedded original-report texts are the portable, hash-checked evidence copy.
    attached = attach_reference_cards(bundle, read_json(prepared / "reference-cards.json"))
    require(attached == bundle, "Reference-card context differs from frozen evidence")
    return bundle


class CodexJudge:
    """Single-turn, schema-constrained calls with a hard task cap and no retries."""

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
        with tempfile.TemporaryDirectory(prefix="actaint-judge-v6-") as directory:
            codex_transport.run_job(job, self.settings, Path(directory))
        reply = read_json(prefix.with_suffix(".codex-reply.json"))
        require(reply["ok"], "Judge CLI failed; raw events and errors are retained")
        data = json.loads(reply["content"])
        require(isinstance(data, dict), "Judge response must be a JSON object")
        save(prefix.with_suffix(".parsed.json"), data)
        return data


def write_queues(destination: Path, result: dict) -> None:
    save(destination / "review-queue.json", {
        "case_id": result["case_id"], "result_sha256": digest(destination / "result.json"),
        "extra_pending_review": [f for f in result["findings"] if f["status"] == "extra_pending_review"],
        "other_unmatched": [f for f in result["findings"] if f["status"] not in {"known_tp", "extra_pending_review"}],
        "matching_disagreements": result.get("disagreements", []),
        "counting_conflicts": result.get("counting_conflicts", []),
        "extraction_coverage_gaps": result.get("extraction_coverage_gaps", []),
        "matching_metrics": result.get("matching_metrics", {}),
        "context_location": "result.json#matching_context",
        "summary": result["summary"],
    })
    save(destination / "matching-disagreements.json", {
        "result_sha256": digest(destination / "result.json"),
        "disagreements": result.get("disagreements", []),
        "counting_conflicts": result.get("counting_conflicts", []),
        "metrics": result.get("matching_metrics", {}),
        "matching_errors": [e for e in result["errors"] if e["stage"] in {"match", "match_lenient"}],
    })


def run_prepared(prepared: Path, settings: dict, output: Path | None = None, *, synthetic: bool = False) -> Path:
    prepared = prepared.resolve()
    bundle = verify_prepared(prepared)
    require(min(settings["max_requests"], settings["request_timeout_seconds"], settings["max_input_chars"]) > 0,
            "Judge budgets must be positive")
    auth = subprocess.run(["codex", "login", "status"], capture_output=True, text=True)
    require(auth.returncode == 0 and "ChatGPT" in auth.stdout + auth.stderr,
            "Subscription backend requires Codex ChatGPT login")
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    destination = new_directory("judge-runs", output, "v6-judge")
    shutil.copytree(prepared, destination / "input")
    save(destination / "manifest.json", {
        "schema_version": 3, "protocol_id": PROTOCOL_ID, "backend": "codex_cli_subscription",
        "synthetic": synthetic, "settings": settings, "codex_version": version,
        "prepared_sha256": digest(prepared / "prepared.json"), "identity": bundle["identity"],
        "reference_quality": bundle["reference_quality"], "output_schema_enforced": True,
        "budget_unit": "CLI tasks; internal HTTP attempts are not observable",
        "harness_is_experimental_factor": True, "model_identity_independently_verified": False,
        "temperature_and_top_p_applied": False, "automatic_retries": 0,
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
    require(original.get("protocol_id") == PROTOCOL_ID, "Use the legacy entrypoint for historical judgments")
    result = REVIEW_ACTIONS[action](original, read_json(decisions))
    result["review_parent"] = {"path": str(evaluation.resolve()), "sha256": digest(evaluation)}
    result["review_execution"] = {"model_calls": 0, "type": action}
    destination = new_directory("judge-reviews", output, "v6-" + action)
    shutil.copyfile(evaluation, destination / "parent-result.json")
    shutil.copyfile(decisions, destination / "human-decisions.json")
    save(destination / "result.json", result)
    write_queues(destination, result)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Freeze v6 inputs offline; no inference")
    prep.add_argument("--detector-run", required=True, type=Path)
    prep.add_argument("--output", type=Path)
    prep.add_argument("--examples", type=Path)
    prep.add_argument("--reference-cards", type=Path)
    prep.add_argument("--split", choices=("test", "development", "calibration"), default="test")
    prep.add_argument("--project-id", help="Explicit stable project identity if frozen metadata cannot identify it")
    run = commands.add_parser("run", help="Consume explicitly budgeted Codex subscription tasks")
    run.add_argument("--prepared", required=True, type=Path)
    run.add_argument("--model", default=DEFAULT_MODEL)
    run.add_argument("--reasoning-effort", choices=("low", "medium", "high", "xhigh", "max"), default="high")
    run.add_argument("--max-tasks", required=True, type=int)
    run.add_argument("--request-timeout", type=int, default=300)
    run.add_argument("--max-input-chars", type=int, default=500000)
    run.add_argument("--output", type=Path)
    for action in REVIEW_ACTIONS:
        human = commands.add_parser(action, help="Append explicit human decisions offline; preserve parent")
        human.add_argument("--evaluation", required=True, type=Path)
        human.add_argument("--decisions", required=True, type=Path)
        human.add_argument("--output", type=Path)
    export = commands.add_parser("export-examples", help="Export human matching reviews from calibration split only")
    export.add_argument("--evaluation", required=True, type=Path)
    export.add_argument("--base-examples", type=Path, default=DEFAULT_EXAMPLES)
    export.add_argument("--version", required=True)
    export.add_argument("--output", required=True, type=Path)
    template = commands.add_parser("reference-template", help="Write a draft card; drafts cannot be used for scoring")
    template.add_argument("--detector-run", required=True, type=Path)
    template.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        destination = prepare(args.detector_run, args.output, args.examples, split=args.split,
                              project_id=args.project_id, reference_cards=args.reference_cards)
    elif args.command == "run":
        destination = run_prepared(args.prepared, {"model": args.model, "reasoning_effort": args.reasoning_effort,
            "max_requests": args.max_tasks, "request_timeout_seconds": args.request_timeout,
            "max_input_chars": args.max_input_chars}, args.output)
    elif args.command in REVIEW_ACTIONS:
        destination = review_result(args.evaluation, args.decisions, args.output, action=args.command)
    else:
        if args.command == "export-examples":
            data = export_examples(read_json(args.evaluation), digest(args.evaluation),
                                   read_json(args.base_examples), args.version)
        else:
            data = reference_card_template(legacy.load_detector_bundle(args.detector_run))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x") as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        destination = args.output.resolve()
    print(json.dumps({"command": args.command, "output": str(destination)}, ensure_ascii=False))
    if args.command == "run":
        return 0 if read_json(destination / "result.json")["summary"]["status"] == "completed" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
