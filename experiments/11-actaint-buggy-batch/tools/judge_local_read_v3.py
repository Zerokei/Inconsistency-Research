"""Versioned, source-only local-read route for experiment 11 Judge screening.

Matching, normalization and attribution retain the frozen v9 core. Only screen
changes its access method: a source catalog is exposed through a read-only MCP
server, never serialized into the model's initial request. This module does not
authorize inference; run_prepared requires a separately supplied task budget.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
from typing import Any

TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
BASELINE = EXPERIMENT.parent / "10-actaint-baseline"
if str(BASELINE / "tools") not in sys.path:
    sys.path.insert(0, str(BASELINE / "tools"))

from judge_core import validate_screening
from resource_guard import ResourceGuard, ResourceUnavailable
import judge_codex_transport_v2 as transport

PROTOCOL_ID = "actaint-screen-local-read-v3"
PROMPT = EXPERIMENT / "evaluation/prompts/screen-local-read-v3.txt"
STAGES = {"normalize": "normalize-v2.txt", "match": "match-strict-v3.txt",
          "match_lenient": "match-lenient-v3.txt", "align": "align-v1.txt"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _new_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def validated_sources(sources: list[dict]) -> list[dict]:
    _require(isinstance(sources, list) and bool(sources), "Missing frozen detector sources")
    out, seen = [], set()
    for row in sources:
        _require(isinstance(row, dict), "Source row must be an object")
        name, text = row.get("path"), row.get("text")
        _require(isinstance(name, str) and isinstance(text, str), "Invalid source fields")
        path = PurePosixPath(name)
        _require(name == path.as_posix() and not path.is_absolute() and ".." not in path.parts
                 and "\\" not in name and path.suffix == ".sol" and name not in seen,
                 "Source paths must be unique canonical relative Solidity paths")
        _require(not any(part.casefold() in {"buggy", "fixed", "description", "datasets"}
                         for part in path.parts), "Non-neutral source path")
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        _require(row.get("sha256") == sha, "Frozen source content/hash mismatch")
        seen.add(name)
        out.append({"path": name, "sha256": sha, "text": text})
    return out


def prepare_source_workspace(sources: list[dict], destination: Path) -> Path:
    rows = validated_sources(sources)
    _require(not destination.exists(), "Source workspace must be new")
    destination.mkdir(parents=True)
    catalog = destination / "catalog.json"
    _new_json(catalog, {"schema_version": 1, "sources": rows})
    _new_json(destination / "manifest.json", {
        "protocol_id": PROTOCOL_ID, "catalog_sha256": digest(catalog),
        "sources": [{"path": r["path"], "sha256": r["sha256"],
                     "line_count": len(r["text"].splitlines())} for r in rows],
        "scope": "Exact frozen detector source text only; no reference, fixed source or case metadata",
    })
    verify_source_workspace(destination)
    return destination


def verify_source_workspace(workspace: Path) -> list[dict]:
    _require(not workspace.is_symlink(), "Source workspace must not be a symlink")
    for name in ("catalog.json", "manifest.json"):
        _require((workspace / name).is_file() and not (workspace / name).is_symlink(),
                 "Invalid source workspace file")
    manifest = json.loads((workspace / "manifest.json").read_text())
    _require(manifest["protocol_id"] == PROTOCOL_ID
             and digest(workspace / "catalog.json") == manifest["catalog_sha256"],
             "Source catalog identity changed")
    catalog = json.loads((workspace / "catalog.json").read_text())
    _require(set(catalog) == {"schema_version", "sources"} and catalog["schema_version"] == 1,
             "Unexpected source catalog fields")
    rows = validated_sources(catalog["sources"])
    expected = [{"path": r["path"], "sha256": r["sha256"],
                 "line_count": len(r["text"].splitlines())} for r in rows]
    _require(manifest["sources"] == expected, "Source inventory differs from catalog")
    _require({p.name for p in workspace.iterdir()} == {"catalog.json", "manifest.json"},
             "Unexpected material in source workspace")
    return rows


def screen_input(payload: dict, sources: list[dict], forbidden_markers=()) -> dict:
    """Project a stock-v9 screen request to a small, GT-free navigation input."""
    _require(set(payload) == {"finding", "sources", "neutral_context"},
             "Unexpected screen payload fields")
    numbered = [{"path": r["path"], "numbered_source": "\n".join(
        f"{n}: {line}" for n, line in enumerate(r["text"].splitlines(), 1))} for r in sources]
    _require(payload["sources"] == numbered, "Screen sources differ from the frozen workspace")
    finding = payload["finding"]
    _require(isinstance(finding, dict)
             and set(finding) == {"id", "summary", "root_cause", "in_scope", "evidence"},
             "Screen input must contain exactly the normalized detector finding")
    _require(isinstance(payload["neutral_context"], str), "Neutral context must be text")
    _require(bool(re.fullmatch(r"F-[1-9][0-9]*", str(finding["id"])))
             and finding["in_scope"] is True, "Screen needs an in-scope detector finding ID")
    _require(all(isinstance(finding[k], str) and finding[k].strip() for k in ("summary", "root_cause"))
             and isinstance(finding["evidence"], list), "Invalid detector finding text")
    context = payload["neutral_context"]
    _require(not context or bool(re.fullmatch(
        r"Solidity (?:(?:compiler versions?) used by the detector: )?"
        r"[0-9]+\.[0-9]+\.[0-9]+(?:, [0-9]+\.[0-9]+\.[0-9]+)*\.?", context)),
        "Screen neutral context must contain only compiler version metadata")
    for row in finding["evidence"]:
        _require(isinstance(row, dict) and set(row) == {"block_id", "quote"},
                 "Unexpected finding evidence fields")
    projected = {"finding": finding,
            "source_files": [{"path": r["path"], "line_count": len(r["text"].splitlines())}
                             for r in sources],
            "neutral_context": payload["neutral_context"],
            "source_access": "Use case_sources.list_files, search_code, read_lines; original 1-based lines."}
    serialized = json.dumps(projected, ensure_ascii=False)
    markers = ("datasets/test_cases/", "datasets/excluded_cases/", "buggy/", "fixed/",
               "/Users/", "/home/", "/private/", "evaluation_reference", "ground_truth")
    _require(not any(marker and marker in serialized for marker in (*markers, *forbidden_markers)),
             "Private path or evaluation metadata in screen input")
    private_paths = re.compile(r"(?<![\w:/])/(?:[A-Za-z0-9_.~-]+/)+[A-Za-z0-9_.~/-]*"
                               r"|(?<!\w)[A-Za-z]:[\\/]|\\\\[A-Za-z0-9_.-]+\\")
    strings = [finding["summary"], finding["root_cause"], context,
               *(row["quote"] for row in finding["evidence"])]
    _require(not any(private_paths.search(value) for value in strings),
             "Absolute host path in screen input")
    return projected


def read_audit(path: Path) -> list[dict]:
    _require(path.is_file() and not path.is_symlink(), "Missing source read audit")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    _require(all(isinstance(row, dict) for row in rows), "Malformed source read audit")
    return rows


def validate_read_screening(reply: dict, sources: list[dict], audit: Path) -> dict:
    """A citation must match frozen bytes AND have been returned by read_lines."""
    validate_screening(reply, sources)
    rows = read_audit(audit)
    covered: dict[str, list[tuple[int, int]]] = {}
    by_path = {r["path"]: r for r in sources}
    exhausted = False
    for row in rows:
        if row.get("error_code") in {"tool_budget_exhausted", "returned_chars_budget_exhausted",
                                      "read_budget_exhausted", "budget_exhausted"}:
            exhausted = True
        if row.get("tool") != "read_lines" or row.get("ok") is not True:
            continue
        name = row.get("path")
        _require(name in by_path and row.get("source_sha256") == by_path[name]["sha256"],
                 "Read audit source identity differs from frozen detector input")
        lo, hi = row.get("start_line"), row.get("end_line")
        _require(type(lo) is int and type(hi) is int
                 and 1 <= lo <= hi <= len(by_path[name]["text"].splitlines()), "Invalid audited line range")
        returned = "".join(by_path[name]["text"].splitlines(keepends=True)[lo - 1:hi])
        _require(row.get("returned_text_sha256") == hashlib.sha256(returned.encode("utf-8")).hexdigest(),
                 "Read audit does not bind the exact text returned for this range")
        covered.setdefault(name, []).append((lo, hi))
    _require(any(row.get("tool") == "read_lines" and row.get("ok") is True for row in rows),
             "No successful read_lines call; screen is incomplete because source access was not established")
    _require(not exhausted or reply["decision"] == "insufficient_evidence",
             "Reading budget exhausted; a decisive screen result is not supported")
    for evidence in reply["source_evidence"]:
        intervals = sorted(covered.get(evidence["source_path"], []))
        cursor = evidence["start_line"]
        for lo, hi in intervals:
            if lo > cursor:
                break
            if hi >= cursor:
                cursor = hi + 1
            if cursor > evidence["end_line"]:
                break
        _require(cursor > evidence["end_line"], "Source citation includes lines never returned by read_lines")
    return reply


class LocalReadJudge:
    """v9-compatible ask callback; local source access is enabled only for screen."""
    def __init__(self, sources: list[dict], output: Path, settings: dict):
        _require(type(settings.get("max_requests")) is int and settings["max_requests"] > 0,
                 "An explicit, separate Judge task budget is required")
        self.sources = validated_sources(sources)
        self.output, self.settings = output, dict(settings)
        self.attempted = 0
        self.blocked_reason: str | None = None
        self.case_tool_calls = self.case_returned_chars = 0
        self.workspace = prepare_source_workspace(self.sources, output / "source-workspace")
        (output / "calls").mkdir(parents=True, exist_ok=False)
        self.guard = ResourceGuard(reserve_processes=settings.get("resource_reserve_processes", 256),
                                   wait_seconds=settings.get("resource_wait_seconds", 120))

    def __call__(self, stage: str, payload: dict) -> dict:
        _require(self.blocked_reason is None, f"Judge dispatch stopped: {self.blocked_reason}")
        _require(self.attempted < self.settings["max_requests"], "Judge task budget exhausted")
        _require(stage in {*STAGES, "screen"}, "Unknown Judge stage")
        settings = dict(self.settings)
        if stage == "screen":
            verify_source_workspace(self.workspace)
            initial = screen_input(payload, self.sources, settings.get("_forbidden_screen_markers", ()))
            prompt = PROMPT.read_text()
            tool_remaining = settings.get("max_case_tool_calls", 2048) - self.case_tool_calls
            chars_remaining = settings.get("max_case_returned_chars", 10000000) - self.case_returned_chars
            _require(min(tool_remaining, chars_remaining) > 0, "Case source-reading budget exhausted")
        else:
            initial = payload
            prompt = (BASELINE / "evaluation/prompts" / STAGES[stage]).read_text()
        text = json.dumps(initial, ensure_ascii=False, indent=2)
        _require(len(prompt) + len(text) <= settings.get("max_input_chars", 500000),
                 "Judge initial input too long; no silent truncation")
        self.attempted += 1
        prefix = self.output / "calls" / f"{self.attempted:04d}"
        schema_path = BASELINE / "evaluation/schemas-v9" / f"{stage}.json"
        schema = json.loads(schema_path.read_text())
        job = prefix.with_suffix(".codex-job.json")
        _new_json(job, {"number": self.attempted, "output_schema": schema, "payload": {"messages": [
            {"role": "system", "content": prompt}, {"role": "user", "content": text},
            {"role": "assistant", "content": "Return exactly the requested JSON object."}]}})
        _new_json(prefix.with_suffix(".stage.json"), {"stage": stage, "protocol_id": PROTOCOL_ID,
                  "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "schema_sha256": digest(schema_path),
                  "initial_input_chars": len(prompt) + len(text), "full_sources_in_initial_input": False})
        audit = prefix.with_suffix(".source-reads.jsonl")
        if stage == "screen":
            settings["screen_local_read"] = {
                "reader_script": str((TOOLS / "judge_source_reader_v1.py").resolve()),
                "catalog": str((self.workspace / "catalog.json").resolve()), "audit": str(audit.resolve()),
                "max_tool_calls": min(settings.get("max_tool_calls", 128), tool_remaining),
                "max_returned_chars": min(settings.get("max_returned_chars", 1000000), chars_remaining),
                "max_lines_per_read": settings.get("max_lines_per_read", 300)}
        settings["_before_cli_spawn"] = lambda spawn_error=None: self.guard.wait_ready(
            context="judge_cli_spawn", spawn_error=spawn_error)
        try:
            with tempfile.TemporaryDirectory(prefix="actaint-judge-local-read-") as directory:
                transport.run_job(job, settings, Path(directory))
        except ResourceUnavailable:
            self.blocked_reason = "resource_unavailable"
            raise
        finally:
            if audit.is_file():
                rows = read_audit(audit)
                self.case_tool_calls += len(rows)
                self.case_returned_chars += sum(row.get("returned_chars", 0) for row in rows if row.get("ok"))
        response = json.loads(prefix.with_suffix(".codex-reply.json").read_text())
        if response.get("error_category") == "resource_unavailable":
            self.blocked_reason = "resource_unavailable"
        _require(response.get("ok") is True, "Judge transport failed; original diagnostics retained")
        result = json.loads(response["content"])
        if stage == "screen":
            verify_source_workspace(self.workspace)
            validate_read_screening(result, self.sources, audit)
        _new_json(prefix.with_suffix(".parsed.json"), result)
        return result


def run_prepared(prepared: Path, output: Path, settings: dict) -> Path:
    """Run an explicitly budgeted frozen v9 case using the new screen route.

    This is a single-case integration entry, not an experiment-11 batch adapter.
    """
    from llm_judge_v9 import verify_prepared, write_queues
    from judge_core_v9 import evaluate
    bundle = verify_prepared(prepared.resolve())
    _require(not output.exists() and not output.resolve().is_relative_to(prepared.resolve()),
             "Judge output must be new and outside its frozen input")
    output.mkdir(parents=True)
    shutil.copytree(prepared, output / "input")
    _new_json(output / "local-read-protocol.json", json.loads(
        (EXPERIMENT / "evaluation/protocol-screen-local-read-v3.json").read_text()))
    _new_json(output / "manifest.json", {
        "screen_protocol_id": PROTOCOL_ID, "scoring_protocol_id": "actaint-evaluation-v9",
        "prepared_sha256": digest(prepared / "prepared.json"), "settings": settings,
        "source_scope": "Registered protocol sources plus the import closure from selected mounted compilation inputs; supporting code is supplementary evidence for this screen only and does not establish that ACTaint's detector LLM saw or used it.", "automatic_model_retries": 0,
        "code_sha256": {name: digest(TOOLS / name) for name in
            ("judge_local_read_v3.py", "judge_source_reader_v1.py", "judge_codex_transport_v2.py")},
        "prompt_sha256": digest(PROMPT),
        "protocol_sha256": digest(EXPERIMENT / "evaluation/protocol-screen-local-read-v3.json")})
    judge = LocalReadJudge(bundle["sources"], output,
                          dict(settings, _forbidden_screen_markers=(bundle["case_id"],)))
    result = evaluate(bundle, judge)
    result["execution"] = {"screen_protocol_id": PROTOCOL_ID, "cli_tasks_attempted": judge.attempted,
                           "case_tool_calls": judge.case_tool_calls,
                           "case_returned_chars": judge.case_returned_chars,
                           "dispatch_stopped_reason": judge.blocked_reason,
                           "model": settings["model"], "reasoning_effort": settings["reasoning_effort"]}
    _new_json(output / "result.json", result)
    write_queues(output, result)
    return output


def prepare_batch_sources(compat_index: Path, plan_path: Path, source_map_path: Path, output: Path) -> dict:
    """Offline source-only preparation; does not create or relax GT references."""
    from detector_result_compat_v1 import verify as verify_compat
    verify_compat(compat_index.parent)
    _require(not output.exists(), "Batch source output must be new")
    compatibility = json.loads((compat_index.parent / "compatibility-manifest.json").read_text())
    anchors = compatibility["source_plan_hashes"]
    _require(digest(plan_path) == anchors["first_plan"]["sha256"],
             "Source plan differs from the frozen selected detection plan")
    parent_summary = Path(anchors["first_summary"]["path"])
    if not parent_summary.is_absolute():
        parent_summary = EXPERIMENT.parents[1] / parent_summary
    summary = json.loads(parent_summary.read_text())
    _require(digest(source_map_path) == summary["inputs"]["source_map"]["sha256"],
             "Source map differs from the frozen detector identity mapping")
    index = json.loads(compat_index.read_text())
    plan = json.loads(plan_path.read_text())
    source_map = json.loads(source_map_path.read_text())
    samples = {r["sample_id"] for r in index["roots"]}
    root_status = Counter(r["status_class"] for r in index["roots"])
    _require(set(root_status) <= {"success", "no_candidates"}, "Incomplete detector cases cannot be prepared")
    cases = [r for r in source_map["cases"] if r.get("input_status") == "included"]
    _require(samples == {r["opaque_alias"] for r in cases}, "Source map differs from selected detection cases")
    rows = []
    for case in cases:
        _require(bool(re.fullmatch(r"sample-[0-9a-f]+", case["opaque_alias"])), "Invalid neutral sample alias")
        sources = []
        for s in case["sources"]:
            choices = [e for e in plan["entries"] if e["sample_id"] == case["opaque_alias"]
                       and e["entrypoint_sha256"] == s["sha256"]]
            _require(bool(choices), "Registered source absent from fixed detector plan")
            entry = choices[0]
            path = EXPERIMENT / entry["source_dir"] / entry["entrypoint"]
            _require(not path.is_symlink() and path.is_file() and digest(path) == s["sha256"],
                     "Frozen detector source identity changed")
            sources.append({"path": s["relative_path"], "sha256": s["sha256"],
                            "text": path.read_bytes().decode("utf-8")})
        destination = output / case["opaque_alias"]
        prepare_source_workspace(sources, destination)
        rows.append({"sample_id": case["opaque_alias"], "case_id_host_only": case["case_id"],
                     "workspace": case["opaque_alias"], "manifest_sha256": digest(destination / "manifest.json")})
    summary = {"protocol_id": PROTOCOL_ID, "case_count": len(rows),
               "source_count": sum(len(c["sources"]) for c in cases), "model_calls": 0,
               "judge_inputs_prepared": False, "source_workspaces": rows,
               "inputs_sha256": {"compat_index": digest(compat_index), "plan": digest(plan_path),
                                 "source_map": digest(source_map_path)}}
    _new_json(output / "index.host-only.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare-sources", help="Offline source workspaces only; zero inference")
    prepare.add_argument("--compat-index", type=Path, required=True)
    prepare.add_argument("--plan", type=Path, required=True)
    prepare.add_argument("--source-map", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    verify = sub.add_parser("verify-sources")
    verify.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare-sources":
        result = prepare_batch_sources(args.compat_index, args.plan, args.source_map, args.output)
        print(json.dumps({k: v for k, v in result.items() if k != "source_workspaces"}))
    else:
        rows = verify_source_workspace(args.workspace)
        print(json.dumps({"verified": True, "source_count": len(rows), "model_calls": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
