"""Read-only, model-free verification of saved experiment checkpoints.

Run from the repository root with PYTHONPATH=experiments/_shared, or use the
unified entry point: uv run python experiments/_shared/verify.py
"""
from __future__ import annotations

from collections import Counter
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace

from src.artifacts import PATH_FIELDS, archived_relative_path, read_json, resolve_path
from src.detection.input_builder import build_project_input

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())


def load_tool(experiment: Path, name: str):
    spec = importlib.util.spec_from_file_location(f"checkpoint_{experiment.name}_{name}", experiment / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_runtime_summary_in_legacy_view(root: Path, experiment: Path) -> dict:
    """Adapt the frozen exp04 summarizer's ROOT/src assumptions temporarily."""
    with tempfile.TemporaryDirectory(prefix="checkpoint-legacy-layout-") as temporary:
        view = Path(temporary) / "repository"
        view.mkdir()
        for name in ("datasets", "experiments", "misc"):
            if name == "datasets":
                if (root / "datasets/raw").is_dir():
                    (view / name).symlink_to(root / name, target_is_directory=True)
                else:
                    (view / name).mkdir()
            else:
                (view / name).symlink_to(root / name, target_is_directory=True)
        (view / "src").symlink_to(root / "experiments/_shared/src", target_is_directory=True)

        runtime = load_tool(experiment, "summarize_runtime")
        runtime.REPO = view
        runtime.EXP = view / "experiments/04-astra-ultra-pilot"
        runtime.MEDIUM = view / "experiments/02-astra-medium-pilot"
        runtime.HIGH = view / "experiments/03-astra-high-pilot"

        def read_from_view(path):
            """Read frozen JSON, resolving path fields into the temp alias view."""
            data = json.loads(Path(path).read_text(encoding="utf-8"))

            def rebase(value, key=None, parent=None):
                if isinstance(value, list):
                    return [rebase(item, key, parent) for item in value]
                if not isinstance(value, dict):
                    is_report_path = key == "path" and isinstance(parent, dict) and {
                        "model", "status"
                    } <= parent.keys()
                    if (key in PATH_FIELDS or is_report_path) and isinstance(value, str) and value:
                        resolved = resolve_path(value, root)
                        if resolved.is_relative_to(root.resolve()):
                            return str(view / resolved.relative_to(root.resolve()))
                        archived_relative = archived_relative_path(resolved)
                        if archived_relative is not None:
                            target = view / archived_relative
                            if not target.exists() and not target.is_symlink():
                                target.parent.mkdir(parents=True, exist_ok=True)
                                target.symlink_to(resolved, target_is_directory=resolved.is_dir())
                            return str(target)
                        return str(resolved)
                    return value
                return {name: rebase(item, name, value) for name, item in value.items()}

            return rebase(data)

        # The historical tool expects ROOT-relative paths. Rebase only its
        # declared filesystem fields into this disposable view; prompts and
        # cached identity fields stay byte-for-byte as stored.
        runtime.read = read_from_view
        return runtime.build_summary()


def verify(root: Path = ROOT) -> dict:
    """Validate frozen inputs, cached identities and independently rebuilt scores."""
    report = {"model_calls": 0, "experiments": []}
    for slug, evaluator_name in (("02-astra-medium-pilot", "evaluate_pilot"),
                                 ("03-astra-high-pilot", "evaluate_high"),
                                 ("04-astra-ultra-pilot", "evaluate_ultra")):
        experiment = root / "experiments" / slug
        sample = read_json(experiment / "sample.json", root)
        for relative, expected in sample.get("baseline_eval_sha256", {}).items():
            if hashlib.sha256(resolve_path(relative, root).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Frozen baseline evaluation changed: {relative}")
        audits = sample if isinstance(sample, list) else sample["audits"]
        additions = []
        for audit in audits:
            # Read old sample identifiers through the artifact path resolver so
            # frozen datasets/<corpus>/... values keep their identity while the
            # bytes come from datasets/raw/2021-2024/.
            source = resolve_path(
                Path("datasets") / audit["audit_id"] / "source_code", root
            )
            frozen = {item["path"] for item in audit["source_files"]}
            additions.extend(str(path.relative_to(root)) for path in source.rglob("*.sol")
                             if path.relative_to(source).as_posix() not in frozen)
            # Rebuild the declared frozen file set; additions remain visible and
            # never silently become part of an old experiment's model input.
            with tempfile.TemporaryDirectory(prefix="checkpoint-sources-") as temp:
                audit_copy = Path(temp) / audit["audit_id"]
                for item in audit["source_files"]:
                    path = source / item["path"]
                    if not path.resolve().is_relative_to(source.resolve()):
                        raise ValueError(f"Source file escapes audit: {path}")
                    if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                        raise ValueError(f"Frozen source file changed: {path}")
                    target = audit_copy / "source_code" / item["path"]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, target)
                prompt = build_project_input(audit_copy)
            expected = audit.get("source_bundle_sha256", audit.get("input_sha256"))
            if not expected or hashlib.sha256(prompt.encode()).hexdigest() != expected:
                raise ValueError(f"Frozen source input changed: {slug}/{audit['audit_id']}")

        runner = load_tool(experiment, "run_codex")
        expected_inputs = {audit["audit_id"]: audit["source_bundle_sha256"] for audit in audits}
        counts = Counter()
        original_run = runner.subprocess.run

        def forbid_subprocess(*args, **kwargs):
            raise RuntimeError("Checkpoint verification must never call a subprocess or model")

        runner.subprocess.run = forbid_subprocess
        try:
            for stage in ("detection", "eval"):
                request_audits = []
                for path in sorted((experiment / "requests" / stage).glob("*.json")):
                    if path.name == "index.json":
                        continue
                    request = read_json(path, root)
                    request_audits.append(request["audit_id"])
                    if stage == "detection":
                        if (hashlib.sha256(request["prompt"].encode()).hexdigest()
                                != expected_inputs.get(request["audit_id"])
                                or request["instructions"] != runner.DETECTION_PROMPT):
                            raise ValueError(f"Frozen detector request changed: {path}")
                    out = resolve_path(request["output_path"], root)
                    meta_path = out.with_suffix(".meta.json")
                    if not meta_path.is_file():
                        counts[f"{stage}_pending"] += 1
                        continue
                    meta = read_json(meta_path, root)
                    blocked = (meta.get("status") == "failed" and
                               "flagged for possible cybersecurity risk" in json.dumps(meta.get("errors", [])).lower())
                    if meta.get("status") != "ok" and not blocked:
                        counts[f"{stage}_{meta.get('status', 'unknown')}"] += 1
                        continue
                    if not blocked and not out.is_file():
                        raise ValueError(f"Successful output missing: {out}")
                    with contextlib.redirect_stdout(io.StringIO()):
                        cached = runner.run_request(request)
                    if cached != meta:
                        raise ValueError(f"Cache identity changed: {path}")
                    counts[f"{stage}_{'blocked' if blocked else 'verified'}"] += 1
                if len(request_audits) != len(set(request_audits)):
                    raise ValueError(f"Duplicate request audits: {slug}/{stage}")
                if stage == "detection" and set(request_audits) != set(expected_inputs):
                    raise ValueError(f"Frozen detector request cohort changed: {slug}")
        finally:
            runner.subprocess.run = original_run

        evaluator = load_tool(experiment, evaluator_name)
        with tempfile.TemporaryDirectory(prefix="checkpoint-verify-") as temp:
            summary = evaluator.ingest(SimpleNamespace(
                requests=experiment / "requests/eval", responses=experiment / "responses/eval",
                output=Path(temp) / "summary.json", allow_partial=True))
        saved = read_json(experiment / "results/eval/pilot_summary.json", root)
        for key in ("rows", "per_audit", "complete", "requested_audits", "evaluated_audits",
                    "pending_audits", "paired_deltas", "completed_pair_rows", "completed_triplet_rows"):
            if saved.get(key) != summary.get(key):
                raise ValueError(f"Saved scoring changed: {slug}/{key}")
        if slug != "02-astra-medium-pilot":
            previous = root / "experiments" / ("02-astra-medium-pilot" if slug.startswith("03") else "03-astra-high-pilot")
            transitions = load_tool(experiment, "compare_verdicts").build_transitions(
                summary, previous / "results/eval/pilot_summary.json")
            original = read_json(experiment / "results/eval/verdict_transitions.json", root)
            for key in ("per_gt", "totals", "complete", "evaluated_audits", "evaluated_gt_total"):
                if original.get(key) != transitions.get(key):
                    raise ValueError(f"Saved per-GT comparison changed: {slug}/{key}")
        report["experiments"].append({"id": slug, "source_bundles_verified": len(audits),
                                      **counts, "scores_match": True,
                                      "working_source_additions_outside_frozen_sample": sorted(additions)})

    ultra = root / "experiments/04-astra-ultra-pilot"
    # This historical exp04 tool hashes/imports through its old root-level
    # ``src`` path. Keep that layout only for the duration of this read-only call.
    runtime = _build_runtime_summary_in_legacy_view(root, ultra)
    historical = read_json(ultra / "results/runtime_summary.json", root)
    for relative, expected in historical["artifact_sha256"].items():
        if hashlib.sha256(resolve_path(relative, root).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Historical artifact changed: {relative}")
    report["runtime_checks_passed"] = runtime["all_checks_passed"]
    report["historical_artifact_hashes_verified"] = len(historical["artifact_sha256"])
    return report


def main():
    try:
        print(json.dumps(verify(), ensure_ascii=False, indent=2))
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        raise SystemExit(f"Checkpoint verification failed: {exc}") from exc


if __name__ == "__main__":
    main()
