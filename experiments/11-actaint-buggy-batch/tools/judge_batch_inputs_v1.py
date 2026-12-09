"""Offline, versioned case-level Judge preparation. Never invokes inference.

Each case retains the exact v9 prepared format. The outer package binds all
cases, selected detector evidence, supporting compilation sources and the
complete local-read runtime; verification never needs the mutable dataset.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile
from typing import Any

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
BASELINE = EXPERIMENT.parent / "10-actaint-baseline"
REPOSITORY = EXPERIMENT.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(BASELINE / "tools"))

import llm_judge_v9 as v9
from judge_inputs_v9 import capture_references, verify_reference_snapshot
from judge_inputs_v6 import build_identity, validate_examples, validate_examples_for_identity
from judge_core_v9 import _validate_bundle
import judge_local_read_v2 as screen_runtime
from judge_local_read_v2 import prepare_source_workspace, verify_source_workspace

PROTOCOL_ID = "actaint-case-inputs-v1"
ACCEPTED = ["source_checked", "human_reviewed"]
DEFAULT_COMPAT = EXPERIMENT / "results/sink-format-compat-v1/index.json"
DEFAULT_PLAN = EXPERIMENT / "plan.ready-v2.json"
DEFAULT_MAP = EXPERIMENT / "prepared/20261030-v1/provenance/source-map.json"
DEFAULT_DATASET = REPOSITORY / "datasets/manifest.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def child(root: Path, name: str) -> Path:
    require(isinstance(name, str) and "\\" not in name, "Invalid package path")
    relative = PurePosixPath(name)
    require(bool(name) and not relative.is_absolute() and ".." not in relative.parts
            and relative.as_posix() == name, "Noncanonical package path")
    path = root / name
    for parent in (path, *path.parents):
        if parent == root.parent:
            break
        require(not parent.is_symlink(), "Package symlinks are forbidden")
    path.resolve().relative_to(root.resolve())
    return path


def inventory(root: Path) -> dict[str, str]:
    out = {}
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), "Package symlinks are forbidden")
        if path.is_file():
            out[path.relative_to(root).as_posix()] = digest(path)
    return out


def freeze_runtime(destination: Path) -> None:
    """Preserve the sibling directory layout expected by the frozen adapters."""
    baseline = destination / "10-actaint-baseline"
    for name, source in v9.code_sources().items():
        target = baseline / "tools" / name
        if name in {v9.HELPER_FILENAME, v9.METADATA_HELPER_FILENAME}:
            target = baseline / "tools/judge_v9_helpers" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for source in (BASELINE / "evaluation/prompts").iterdir():
        if source.is_file():
            target = baseline / "evaluation/prompts" / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    for source in (BASELINE / "evaluation/schemas-v9").glob("*.json"):
        target = baseline / "evaluation/schemas-v9" / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for name in ("protocol-v9.json", "calibration-examples-v2.json"):
        shutil.copyfile(BASELINE / "evaluation" / name, baseline / "evaluation" / name)
    for source in TOOLS.glob("*.py"):
        if source.name.startswith("test_"):
            continue
        target = destination / "11-actaint-buggy-batch/tools" / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for relative in ("evaluation/protocol-screen-local-read-v1.json",
                     "evaluation/prompts/screen-local-read-v1.txt",
                     "evaluation/protocol-screen-local-read-v2.json",
                     "evaluation/prompts/screen-local-read-v2.txt"):
        target = destination / "11-actaint-buggy-batch" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXPERIMENT / relative, target)


def write_case(destination: Path, bundle: dict, snapshot: dict, examples: bytes) -> None:
    """Use the unmodified v9 manifest/reader contract, not a lookalike schema."""
    destination.mkdir(parents=True)
    library = validate_examples(json.loads(examples))
    validate_examples_for_identity(library, bundle["identity"])
    bundle["calibration"] = {"version": library["version"],
                             "sha256": hashlib.sha256(examples).hexdigest(),
                             "examples": deepcopy(library["examples"])}
    verify_reference_snapshot(bundle, snapshot)
    _validate_bundle(bundle)
    v9.verify_legacy_reuse(BASELINE / "evaluation/prompts")
    save(destination / "bundle.json", bundle)
    save(destination / "reference-snapshot.json", snapshot)
    shutil.copyfile(BASELINE / "evaluation/protocol-v9.json", destination / "protocol.json")
    (destination / "calibration-examples.json").write_bytes(examples)
    for folder in ("runner", "prompts", "schemas"):
        (destination / folder).mkdir()
    for filename, source in v9.code_sources().items():
        shutil.copyfile(source, destination / "runner" / filename)
    for filename in (*v9.STAGES.values(), *v9.PROMPT_AUXILIARY):
        shutil.copyfile(BASELINE / "evaluation/prompts" / filename,
                        destination / "prompts" / filename)
    for stage in v9.STAGES:
        shutil.copyfile(BASELINE / "evaluation/schemas-v9" / f"{stage}.json",
                        destination / "schemas" / f"{stage}.json")
    save(destination / "prepared.json", {
        "schema_version": 4, "protocol_id": v9.PROTOCOL_ID,
        "status": "prepared_no_inference", "files_sha256": inventory(destination),
        "model_calls": 0, "case_id": bundle["case_id"],
        "default_model": "gpt-6-astra", "default_reasoning_effort": "high",
        "maximum_tasks_without_retries": v9.TASK_FORMULA,
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "identity": bundle["identity"], "gt_readiness": bundle["gt_readiness"],
        "review_distribution": v9.review_distribution(bundle),
        "reference_source": "Frozen compact metadata v3 and hash-bound reference attachments",
        "reference_snapshot_sha256": digest(destination / "reference-snapshot.json"),
        "calibration_version": library["version"],
        "calibration_sha256": hashlib.sha256(examples).hexdigest(),
    })
    v9.verify_prepared(destination)


def freeze_evidence(destination: Path, references: list[dict]) -> dict:
    unique = {}
    for row in references:
        name, expected = row["path"], row["sha256"]
        source = child(REPOSITORY, name)
        require(source.is_file() and digest(source) == expected,
                f"Detector evidence changed: {name}")
        data = source.read_bytes()
        require(len(data) == row["bytes"], f"Detector evidence size changed: {name}")
        if name in unique:
            require(unique[name]["sha256"] == expected, "Ambiguous detector evidence path")
            continue
        blob = destination / "blobs" / expected
        blob.parent.mkdir(parents=True, exist_ok=True)
        if not blob.exists():
            blob.write_bytes(data)
        unique[name] = dict(row, blob="blobs/" + expected)
    result = {"schema_version": 1, "files": list(unique.values())}
    save(destination / "index.host-only.json", result)
    return result


def verify_evidence(root: Path) -> tuple[dict, Any]:
    document = read(root / "index.host-only.json")
    require(document.get("schema_version") == 1, "Unknown evidence storage schema")
    files = {}
    for row in document["files"]:
        require(row["path"] not in files, "Duplicate evidence identity")
        blob = child(root, row["blob"])
        require(blob.is_file() and digest(blob) == row["sha256"]
                and blob.stat().st_size == row["bytes"], "Frozen evidence differs from index")
        files[row["path"]] = row
    def load(ref):
        name = ref["path"] if isinstance(ref, dict) else ref
        require(name in files, "Missing frozen detector evidence: " + str(name))
        row = files[name]
        if isinstance(ref, dict) and ref.get("sha256"):
            require(row["sha256"] == ref["sha256"], "Evidence reference SHA differs")
        return child(root, row["blob"]).read_bytes()
    return document, load


def _stage_sizes(bundle: dict, case: Path) -> dict:
    """Only actual static request sizes; findings-dependent stages stay dynamic."""
    sizes = {}
    if not bundle["report_blocks"]:
        return {"requires_model": False, "static_initial_input_chars": {}}
    for stage in ("match", "match_lenient"):
        prompt = (case / "prompts" / v9.STAGES[stage]).read_text()
        for ref in bundle["references"]:
            payload = {"report_blocks": [{"id": b["id"], "text": b["text"]}
                                          for b in bundle["report_blocks"]],
                       "reference": ref, "calibration_examples": []}
            sizes[stage + ":" + ref["id"]] = len(prompt) + len(json.dumps(payload, ensure_ascii=False, indent=2))
    prompt = (case / "prompts" / v9.STAGES["normalize"]).read_text()
    sizes["normalize"] = len(prompt) + len(json.dumps({"report_blocks": [
        {"id": b["id"], "text": b["text"]} for b in bundle["report_blocks"]]},
        ensure_ascii=False, indent=2))
    require(max(sizes.values()) <= 500000, "A static Judge request exceeds the character gate")
    return {"requires_model": True, "static_initial_input_chars": sizes,
            "align_and_screen": "Depend on future model findings; no synthetic findings saved"}


def prepare_batch(output: Path, *, compat_index: Path = DEFAULT_COMPAT,
                  plan: Path = DEFAULT_PLAN, source_map: Path = DEFAULT_MAP,
                  dataset_manifest: Path = DEFAULT_DATASET) -> Path:
    from judge_batch_reports_v1 import assemble_cases
    from judge_source_context_v1 import expand_sources
    require(not output.exists(), "Use a new versioned output directory")
    parent_bytes = dataset_manifest.read_bytes()
    parent_hash = hashlib.sha256(parent_bytes).hexdigest()
    assembled = assemble_cases(compat_index, plan, source_map)
    maps = {r["case_id"]: r for r in read(source_map)["cases"] if r.get("input_status") == "included"}
    evidence_index = assembled["source_evidence_index"]
    examples = (BASELINE / "evaluation/calibration-examples-v2.json").read_bytes()
    require(validate_examples(json.loads(examples))["examples"] == [],
            "Nonempty calibration requires explicit static payload projection")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".case-inputs-stage-", dir=output.parent) as temporary:
        stage = Path(temporary) / "package"
        stage.mkdir()
        (stage / "dataset-manifest.snapshot.json").write_bytes(parent_bytes)
        shutil.copyfile(compat_index, stage / "compatibility-index.snapshot.json")
        shutil.copyfile(plan, stage / "detector-plan.snapshot.json")
        shutil.copyfile(source_map, stage / "source-map.snapshot.json")
        freeze_runtime(stage / "runtime")
        cases, context_lineages = [], []
        extra_evidence = []
        for detector in assembled["case_bundles"]:
            primary = deepcopy(detector["sources"])
            expanded, context = expand_sources(detector, maps[detector["case_id"]], evidence_index,
                                               repository_root=REPOSITORY)
            excluded_poc_hashes = {s["sha256"] for c in maps.values()
                                   for s in c.get("excluded_public_poc_sources", [])}
            require(not any(s["sha256"] in excluded_poc_hashes for s in expanded),
                    "An excluded public PoC appears in the screen sources")
            detector["sources"] = expanded
            detector["provenance"]["identity_source_scope"] = "registered_protocol_sources"
            detector["provenance"]["screen_source_scope"] = "registered protocol plus frozen mounted import closure"
            bundle, snapshot = capture_references(detector, dataset_manifest, ACCEPTED)
            require(snapshot["dataset_manifest"]["sha256"] == parent_hash,
                    "Dataset manifest changed during reference capture")
            require(bundle["gt_readiness"]["status"] == "ready", "A case has withheld references")
            identity_bundle = dict(bundle, sources=primary)
            bundle["identity"] = build_identity(identity_bundle, snapshot["snapshot_case"], split="test")
            sample = maps[bundle["case_id"]]["opaque_alias"]
            require(sample.startswith("sample-") and "/" not in sample, "Invalid sample alias")
            case = stage / "cases" / sample
            write_case(case, bundle, snapshot, examples)
            workspace = stage / "source-workspaces" / sample
            prepare_source_workspace(expanded, workspace)
            context_lineages.append({"sample_id": sample, "case_id": bundle["case_id"],
                                     "primary_sources": [{k: r[k] for k in ("path", "sha256")} for r in primary],
                                     "context": context})
            extra_evidence.extend(context.get("artifacts", []))
            cases.append({"case_id": bundle["case_id"], "sample_id": sample,
                          "prepared": "cases/" + sample,
                          "prepared_sha256": digest(case / "prepared.json"),
                          "source_workspace": "source-workspaces/" + sample,
                          "source_manifest_sha256": digest(workspace / "manifest.json"),
                          "root_count": len(bundle["detector_roots"]),
                          "primary_source_count": len(primary), "screen_source_count": len(expanded),
                          "report_block_count": len(bundle["report_blocks"]),
                          "gt_readiness": bundle["gt_readiness"],
                          **_stage_sizes(bundle, case)})
        require(dataset_manifest.read_bytes() == parent_bytes, "Dataset manifest changed while freezing references")
        save(stage / "detector-evidence.host-only.json", evidence_index)
        save(stage / "source-contexts.host-only.json", {"schema_version": 1, "host_only": True,
              "protocol_id": PROTOCOL_ID, "cases": context_lineages})
        freeze_evidence(stage / "evidence", evidence_index["files"] + extra_evidence)
        save(stage / "index.host-only.json", {"schema_version": 1, "host_only": True,
              "protocol_id": PROTOCOL_ID, "cases": cases})
        counts = {"case_count": len(cases), "root_count": sum(c["root_count"] for c in cases),
                  "primary_source_count": sum(c["primary_source_count"] for c in cases),
                  "screen_source_count": sum(c["screen_source_count"] for c in cases),
                  "report_block_count": sum(c["report_block_count"] for c in cases),
                  "cases_with_report_blocks": sum(c["report_block_count"] > 0 for c in cases),
                  "cases_without_report_blocks": sum(c["report_block_count"] == 0 for c in cases),
                  "ready_reference_count": sum(c["gt_readiness"]["accepted"] for c in cases)}
        save(stage / "input-protocol.json", {
            "protocol_id": PROTOCOL_ID, "scoring_protocol_id": "actaint-evaluation-v9",
            "screen_access_protocol_id": screen_runtime.PROTOCOL_ID,
            "screen_prompt_sha256": digest(screen_runtime.PROMPT),
            "source_scope": "Registered protocol sources plus supporting import-closure files from selected frozen detector inputs",
            "supporting_sources": "Post-detection screening evidence; not a claim that ACTaint's model received every compilation file",
            "reference_scope": "Unchanged protocol-only source_scope; PoC attachments appear only in GT matching",
            "identity_scope": "Registered protocol sources; common supporting libraries do not become calibration sample identities",
            "report_policy": "Preserve final reports verbatim, including negative reports; no semantic deduplication during preparation",
            "alignment_policy": "Frozen v9 permits matched reference IDs and report quotations, not GT facts",
            "inference_authorized": False, "automatic_retries": 0,
            "model": "gpt-6-astra", "reasoning_effort": "high",
            "budget": "Independent explicit pilot/full Judge budget still required"})
        save(stage / "prepared.json", {
            "schema_version": 1, "protocol_id": PROTOCOL_ID, "status": "prepared_no_inference",
            "files_sha256": inventory(stage), "counts": counts,
            "evaluation_dataset_manifest_sha256": parent_hash,
            "inference_authorized": False, "model_calls": 0, "judge_calls": 0})
        verify_batch(stage)
        stage.rename(output)
    return output


def verify_batch(prepared: Path) -> dict:
    prepared = prepared.resolve()
    manifest = read(prepared / "prepared.json")
    require(manifest.get("schema_version") == 1 and manifest["protocol_id"] == PROTOCOL_ID
            and manifest["status"] == "prepared_no_inference",
            "Wrong case-input package protocol")
    require(manifest.get("inference_authorized") is False and manifest.get("model_calls") == 0
            and manifest.get("judge_calls") == 0, "Preparation must not authorize or claim inference")
    actual = inventory(prepared)
    actual.pop("prepared.json", None)
    require(actual == manifest["files_sha256"], "Package file inventory/hash mismatch")
    require(digest(prepared / "dataset-manifest.snapshot.json") == manifest["evaluation_dataset_manifest_sha256"],
            "Evaluation manifest snapshot mismatch")
    protocol = read(prepared / "input-protocol.json")
    local_protocol_path = prepared / "runtime/11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v2.json"
    local_protocol = read(local_protocol_path)
    require(protocol.get("protocol_id") == PROTOCOL_ID
            and protocol.get("scoring_protocol_id") == v9.PROTOCOL_ID
            and protocol.get("screen_access_protocol_id") == local_protocol.get("protocol_id") == screen_runtime.PROTOCOL_ID
            and protocol.get("inference_authorized") is False, "Package runtime/scoring protocol mismatch")
    require(protocol.get("screen_prompt_sha256") == digest(prepared /
            "runtime/11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v2.txt"),
            "Frozen screen prompt differs from the protocol declaration")
    _, load_artifact = verify_evidence(prepared / "evidence")
    index = read(prepared / "index.host-only.json")
    source_contexts = read(prepared / "source-contexts.host-only.json")
    for document in (index, source_contexts):
        require(document.get("schema_version") == 1 and document.get("protocol_id") == PROTOCOL_ID
                and document.get("host_only") is True, "Invalid host-only case index protocol/schema")
    contexts = {c["case_id"]: c for c in source_contexts["cases"]}
    evidence = read(prepared / "detector-evidence.host-only.json")
    require(evidence.get("schema_version") == 1 and evidence.get("host_only") is True,
            "Invalid detector evidence index schema")
    case_evidence = {c["case_id"]: c for c in evidence["cases"]}
    cases = index["cases"]
    require(len({c["case_id"] for c in cases}) == len(cases)
            and len({c["sample_id"] for c in cases}) == len(cases), "Duplicate case or sample")
    require(set(contexts) == set(case_evidence) == {c["case_id"] for c in cases}
            and len(contexts) == len(source_contexts["cases"])
            and len(case_evidence) == len(evidence["cases"]), "Case evidence/context membership mismatch")
    frozen_map = {c["case_id"]: c for c in read(prepared / "source-map.snapshot.json")["cases"]
                  if c.get("input_status") == "included"}
    excluded_poc_hashes = {s["sha256"] for c in frozen_map.values()
                           for s in c.get("excluded_public_poc_sources", [])}
    require(set(frozen_map) == set(contexts), "Case membership differs from the selected detector sources")
    expected_roots = {e["root_id"]: e["sample_id"] for e in read(prepared / "detector-plan.snapshot.json")["entries"]}
    seen_roots = set()
    totals = Counter()
    for row in cases:
        case = child(prepared, row["prepared"])
        require(digest(case / "prepared.json") == row["prepared_sha256"], "Case manifest mismatch")
        require(read(case / "prepared.json").get("schema_version") == 4, "Wrong per-case prepared schema")
        bundle = v9.verify_prepared(case)
        require(bundle["case_id"] == row["case_id"] and bundle["sample_id"] == row["sample_id"], "Case identity mismatch")
        require(bundle["gt_readiness"]["status"] == "ready", "Case reference readiness changed")
        _validate_bundle(bundle)
        require(frozen_map[row["case_id"]]["opaque_alias"] == row["sample_id"], "Sample mapping changed")
        require(len(bundle["detector_roots"]) == row["root_count"], "Root count mismatch")
        for root_id in bundle["detector_roots"]:
            require(root_id not in seen_roots and expected_roots.get(root_id) == row["sample_id"],
                    "Root is duplicate, missing or assigned to another case")
            seen_roots.add(root_id)
        workspace = child(prepared, row["source_workspace"])
        require(digest(workspace / "manifest.json") == row["source_manifest_sha256"], "Source workspace manifest mismatch")
        sources = verify_source_workspace(workspace)
        require(sources == bundle["sources"], "Screen catalog differs from the frozen Judge sources")
        require(not any(s["sha256"] in excluded_poc_hashes for s in sources), "Public PoC leaked into a source catalog")
        context = contexts[row["case_id"]]
        require(len(context["primary_sources"]) == row["primary_source_count"], "Primary source count mismatch")
        primary_by_path = {s["path"]: s["sha256"] for s in context["primary_sources"]}
        primary = [s for s in sources if s["path"] in primary_by_path]
        require({s["path"]: s["sha256"] for s in primary} == primary_by_path, "Primary source identity changed")
        snapshot = read(case / "reference-snapshot.json")
        require(snapshot["dataset_manifest"]["sha256"] == manifest["evaluation_dataset_manifest_sha256"],
                "Case references use a different evaluation manifest")
        require(build_identity(dict(bundle, sources=primary), snapshot["snapshot_case"], split="test") == bundle["identity"],
                "Case calibration identity no longer matches protocol sources")
        require(len(bundle["report_blocks"]) == row["report_block_count"], "Report block count mismatch")
        require(len({b["id"] for b in bundle["report_blocks"]}) == len(bundle["report_blocks"]), "Duplicate case block ID")
        # Pure-data semantic replay hooks, implemented with the same frozen adapters.
        from judge_batch_reports_v1 import verify_case_reports
        from judge_source_context_v1 import verify_source_contexts
        verify_case_reports(bundle, case_evidence[row["case_id"]], load_artifact)
        verify_source_contexts(primary, sources, context["context"], load_artifact)
        runtime_baseline = prepared / "runtime/10-actaint-baseline"
        for filename in v9.CODE:
            runtime_path = runtime_baseline / "tools" / filename
            if filename in {v9.HELPER_FILENAME, v9.METADATA_HELPER_FILENAME}:
                runtime_path = runtime_baseline / "tools/judge_v9_helpers" / filename
            require(digest(runtime_path) == digest(case / "runner" / filename),
                    "Runtime evaluator differs from the case's frozen runner")
        for filename in (*v9.STAGES.values(), *v9.PROMPT_AUXILIARY):
            require(digest(runtime_baseline / "evaluation/prompts" / filename) == digest(case / "prompts" / filename),
                    "Runtime prompt differs from the case's frozen prompt")
        for stage in v9.STAGES:
            require(digest(runtime_baseline / "evaluation/schemas-v9" / f"{stage}.json") == digest(case / "schemas" / f"{stage}.json"),
                    "Runtime schema differs from the case's frozen schema")
        totals.update(case_count=1, root_count=row["root_count"], primary_source_count=len(primary),
                      screen_source_count=len(sources), report_block_count=len(bundle["report_blocks"]),
                      cases_with_report_blocks=int(bool(bundle["report_blocks"])),
                      cases_without_report_blocks=int(not bundle["report_blocks"]),
                      ready_reference_count=bundle["gt_readiness"]["accepted"])
        require(_stage_sizes(bundle, case) == {k: row[k] for k in _stage_sizes(bundle, case)},
                "Static request preparation metadata mismatch")
    require(seen_roots == set(expected_roots), "The package omits a selected detector root")
    require(dict(totals) == manifest["counts"], "Batch counts disagree with case inputs")
    return {"status": "verified", **dict(totals), "model_calls": 0, "judge_calls": 0,
            "evaluation_dataset_manifest_sha256": manifest["evaluation_dataset_manifest_sha256"]}


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare or verify case-level Judge inputs without inference")
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--compat-index", type=Path, default=DEFAULT_COMPAT)
    prepare.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    prepare.add_argument("--source-map", type=Path, default=DEFAULT_MAP)
    prepare.add_argument("--dataset-manifest", type=Path, default=DEFAULT_DATASET)
    verify = sub.add_parser("verify")
    verify.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        output = prepare_batch(args.output, compat_index=args.compat_index, plan=args.plan,
                               source_map=args.source_map, dataset_manifest=args.dataset_manifest)
        print(json.dumps({"output": str(output), **verify_batch(output)}, ensure_ascii=False))
    else:
        print(json.dumps(verify_batch(args.input), ensure_ascii=False))


if __name__ == "__main__":
    main()
