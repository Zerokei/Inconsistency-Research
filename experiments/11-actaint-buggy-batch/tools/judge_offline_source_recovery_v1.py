"""Zero-inference projection for literal EOL citations and recovered read limits.

No changed verdict, invented text, different source or widened line range is
allowed. Original jobs, responses, source audits and failures remain frozen.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
PROTOCOL = "actaint-offline-source-format-recovery-v1"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def object_sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def canonical_quotes(reply, sources, audit, validate):
    fixed, changes = deepcopy(reply), []
    source_map = {r["path"]: r["text"] for r in sources}
    for n, evidence in enumerate(fixed.get("source_evidence", [])):
        text = source_map[evidence["source_path"]]
        lo, hi = evidence["start_line"], evidence["end_line"]
        if type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi <= len(text.splitlines()):
            raise ValueError("Invalid source range; no location correction is permitted")
        quote = evidence["quote"]
        if not isinstance(quote, str) or not quote:
            raise ValueError("Missing quote")
        joined = "\n".join(text.splitlines()[lo - 1:hi])
        if quote in joined:
            continue
        canonical = quote.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        if not canonical or canonical not in joined:
            raise ValueError("Citation differs beyond line-ending representation")
        evidence["quote"] = canonical
        changes.append({"evidence_index": n, "source_path": evidence["source_path"],
            "start_line": lo, "end_line": hi, "original_quote_sha256": object_sha(quote),
            "effective_quote_sha256": object_sha(canonical),
            "rule": "CRLF/CR to LF and terminal line terminator removal only"})
    validate(fixed, sources, audit)
    return fixed, changes


def recovered_line_limit(events, audit_rows, sources):
    """Match every event to its audit; tolerate only the typed >300-line error."""
    finals = [e["item"] for e in events if e.get("type") == "item.completed"
              and e.get("item", {}).get("type") == "mcp_tool_call"]
    if len(finals) != len(audit_rows):
        raise ValueError("MCP event/audit cardinality differs")
    failures, reads = [], 0
    lengths = {s["path"]: len(s["text"].splitlines()) for s in sources}
    for item, row in zip(finals, audit_rows, strict=True):
        arguments = item.get("arguments")
        if item.get("server") != "case_sources" or item.get("tool") != row.get("tool") \
                or (isinstance(row.get("arguments"), dict) and row["arguments"] != arguments):
            raise ValueError("MCP event/audit identity differs")
        if item.get("status") == "completed":
            if row.get("ok") is not True:
                raise ValueError("Successful event has no successful source audit")
            if item.get("tool") == "read_lines":
                if not isinstance(arguments, dict) or any(row.get(k) != arguments.get(k)
                        for k in ("path", "start_line", "end_line")):
                    raise ValueError("Read event/audit range differs")
                reads += 1
            continue
        if item.get("status") != "failed" or row.get("ok") is not False \
                or item.get("tool") != "read_lines" or row.get("error_code") != "line_limit_exceeded":
            raise ValueError("A non-format tool failure cannot be recovered")
        if not isinstance(arguments, dict) or set(arguments) != {"path", "start_line", "end_line"}:
            raise ValueError("Invalid read parameter shape")
        lo, hi = arguments["start_line"], arguments["end_line"]
        if type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi <= lengths.get(arguments["path"], 0) \
                or hi - lo + 1 <= 300:
            raise ValueError("Failure is not solely a valid range above the 300-line limit")
        content = (item.get("result") or {}).get("content", [])
        detail = json.loads(content[0]["text"]) if content else {}
        if detail != {"ok": False, "error_code": "line_limit_exceeded",
                      "message": "A read may return at most 300 lines"}:
            raise ValueError("Typed source-tool error differs")
        failures.append(arguments)
    if not failures or reads < 1:
        raise ValueError("No allowed error or no successful source access")
    return failures


def load_runtime(prepared):
    tools = prepared / "runtime/11-actaint-buggy-batch/tools"
    baseline = prepared / "runtime/10-actaint-baseline/tools"
    sys.path[:0] = [str(tools), str(baseline)]
    modules = [importlib.import_module(n) for n in
        ("llm_judge_v9", "judge_binary_screen_v1", "judge_local_read_v5", "judge_codex_transport_v4")]
    for module in modules:
        if not Path(module.__file__).resolve().is_relative_to((prepared / "runtime").resolve()):
            raise ValueError("Non-frozen scoring/runtime module")
    return modules


def recover_case(run, prepared, sid, output, components):
    v9, binary, local, transport = components
    bundle = v9.verify_prepared(prepared / "inputs" / sid)
    calls = run / "cases" / sid / "calls"
    saved, proof = {}, []
    for job_path in sorted(calls.glob("*.codex-job.json")):
        prefix = job_path.with_name(job_path.name.replace(".codex-job.json", ""))
        stage = read(prefix.with_suffix(".stage.json"))["stage"]
        meta = read(prefix.with_suffix(".cli-meta.json"))
        events, parse_errors = transport._read_events(prefix.with_suffix(".cli-events.jsonl"))
        analysis = transport._analyze(events)
        if parse_errors or meta.get("exit_code") != 0 or analysis["completed_turns"] != 1 \
                or analysis["failed_turns"] or (stage == "screen" and analysis["startup_notices"]) \
                or (stage != "screen" and analysis["mcp_calls"]) or any(analysis[k] for k in (
                    "disallowed_activity", "unexplained_item_errors", "transport_errors")):
            raise ValueError("Host, transport, model-turn or event error remains fatal")
        envelope = read(prefix.with_suffix(".codex-reply.json"))
        tool_recovery = []
        if envelope.get("ok") is True and meta.get("status") == "completed":
            response = json.loads(envelope["content"])
        elif stage == "screen" and meta.get("error_category") == "mcp_tool_failed":
            audit_rows = local.parent.read_audit(prefix.with_suffix(".source-reads.jsonl"))
            tool_recovery = recovered_line_limit(events, audit_rows, bundle["sources"])
            response = transport._validate_final(prefix.with_suffix(".cli-final.txt").read_text())
        else:
            raise ValueError("No valid completed model response")
        original_hash = object_sha(response)
        changes = []
        if stage == "screen":
            response, changes = canonical_quotes(response, bundle["sources"],
                prefix.with_suffix(".source-reads.jsonl"), local.validate_read_screening)
        payload = json.loads(read(job_path)["payload"]["messages"][1]["content"])
        key = stage + ":" + object_sha(payload)
        if key in saved:
            raise ValueError("Duplicate stage payload")
        saved[key] = {"response": response, "consumed": False}
        proof.append({"stage": stage, "job": str(job_path), "job_sha256": sha(job_path),
            "meta_sha256": sha(prefix.with_suffix(".cli-meta.json")),
            "final_sha256": sha(prefix.with_suffix(".cli-final.txt")),
            "original_response_sha256": original_hash, "effective_response_sha256": object_sha(response),
            "quote_changes": changes, "retained_recovered_parameter_errors": tool_recovery})

    def replay(stage, payload):
        model_input = local.parent.screen_input(payload, bundle["sources"], (bundle["case_id"],)) \
            if stage == "screen" else payload
        key = stage + ":" + object_sha(model_input)
        if key not in saved or saved[key]["consumed"]:
            raise ValueError("Exact saved stage payload missing or repeated")
        saved[key]["consumed"] = True
        return saved[key]["response"]

    result = binary.evaluate(bundle, replay)
    if result.get("errors") or result["summary"].get("operational_incomplete_count") \
            or not all(v["consumed"] for v in saved.values()):
        raise ValueError("Offline replay still has operational failures or unused responses")
    original = run / "cases" / sid / "result.incomplete.json"
    result["execution"] = {**read(original).get("execution", {}),
        "offline_projection_protocol": PROTOCOL, "new_model_calls": 0,
        "original_result_sha256": sha(original)}
    output.mkdir(parents=True, exist_ok=False)
    write(output / "result.json", result)
    binary.write_queues(output, result)
    write(output / "recovery-proof.json", {"new_model_calls": 0, "stages": proof,
        "original_result": str(original), "original_result_sha256": sha(original)})
    return {"sample_id": sid, "case_id": bundle["case_id"], "result": str(output / "result.json"),
        "result_sha256": sha(output / "result.json"), "original_result_sha256": sha(original),
        "status": "completed" if result["summary"]["status"] == "completed" else "evaluated_pending_matching_review"}


def project(run, output):
    run, output = run.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Projection output must be new")
    progress = read(run / "progress.json")
    if progress["status"] not in {"completed", "completed_with_reviews", "stopped"}:
        raise ValueError("Only a terminal sealed run can be projected")
    seal = read(run / "finalization.json")
    actual = {p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file()}
    if actual != set(seal["files_sha256"]) | {"finalization.json"}:
        raise ValueError("Original terminal file inventory changed")
    for relative, digest in seal["files_sha256"].items():
        if sha(run / relative) != digest:
            raise ValueError("Original terminal run changed")
    prepared = Path(read(run / "run-manifest.json")["prepared"])
    components = load_runtime(prepared)
    output.mkdir(parents=True)
    shutil.copyfile(Path(__file__), output / "recovery-code.snapshot.py")
    recovered, rejected = [], []
    for case in progress["queue"]:
        if case["status"] != "evaluated_with_operational_errors":
            continue
        try:
            recovered.append(recover_case(run, prepared, case["sample_id"],
                output / "cases" / case["sample_id"], components))
        except Exception as error:
            rejected.append({"sample_id": case["sample_id"], "case_id": case["case_id"],
                "reason": f"{type(error).__name__}: {error}"})
    result = {"protocol_id": PROTOCOL, "run": str(run),
        "run_seal_sha256": sha(run / "finalization.json"), "new_model_calls": 0,
        "recovered_cases": recovered, "still_unresolved": rejected}
    write(output / "index.json", result)
    write(output / "seal.json", {p.relative_to(output).as_posix(): sha(p)
        for p in output.rglob("*") if p.is_file()})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(project(args.run, args.output), ensure_ascii=False, indent=2))
