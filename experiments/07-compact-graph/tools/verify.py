"""Read-only equivalence, provenance, request isolation and citation inventory."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.analysis.compact_graph import unpack_tables, validate_compact
from src.prompts import GRAPH_AUTHORIZATION_INSTRUCTIONS


def read(path):
    return json.loads(path.read_text())


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    request = read(EXP / "requests/compact-001.json")
    meta = read(EXP / "results/raw/compact-001.meta.json")
    text = (ROOT / request["graph_path"]).read_text()
    compact = json.loads(text)
    original_text = (ROOT / request["original_graph_path"]).read_text()
    original = json.loads(original_text)
    mapping = read(EXP / "provenance/id-map.json")
    equivalent = validate_compact(original, compact, mapping)
    output = (EXP / "results/raw/compact-001.txt").read_text()
    events = [json.loads(line) for line in (EXP / "results/raw/compact-001.events.jsonl").read_text().splitlines()]
    items = [event["item"] for event in events if "item" in event]
    completed = [e for e in events if e["type"] == "turn.completed"]
    failed = [e for e in events if e["type"] in {"error", "turn.failed"}]
    tools = [i for i in items if i.get("type") not in {"agent_message", "reasoning", "error"}]
    compactions = [e for e in events if "compact" in str(e.get("type", "")).lower() or "compact" in str(e.get("item", {}).get("type", "")).lower()]
    messages = [e["item"]["text"] for e in events if e["type"] == "item.completed" and e.get("item", {}).get("type") == "agent_message"]
    prior_request = read(ROOT / "experiments/06-graph-authorization/requests/graph-002.json")
    allowed_diagnostics = (
        "Under-development features enabled: skip_host_skill_discovery.",
        "Code Mode is unavailable because code-mode host is disabled.",
        "Exceeded skills context budget. All skill descriptions were removed",
    )
    upstream = read(EXP / "provenance/upstream.json")
    cli = meta["cli_arguments"]
    checks = {
        "complete_graph_equivalence": equivalent["all_passed"],
        "original_hash_unchanged": digest(original_text) == request["original_graph_sha256"] == mapping["original_sha256"],
        "compact_hash_matches": digest(text) == request["graph_sha256"] == meta["graph_sha256"] == mapping["compact_sha256"],
        "upstream_history_unchanged": all(hashlib.sha256((ROOT / f["path"]).read_bytes()).hexdigest() == f["sha256"] for f in upstream["files"]),
        "same_generic_analysis_instructions": request["instructions"] == GRAPH_AUTHORIZATION_INSTRUCTIONS == prior_request["instructions"],
        "only_complete_compact_graph_in_user_input": request["prompt"] == "BEGIN SOURCE SEMANTIC GRAPH JSON\n" + text + "END SOURCE SEMANTIC GRAPH JSON\n",
        "instructions_hash_matches": digest(request["instructions"]) == request["instructions_sha256"] == meta["instructions_sha256"],
        "prompt_hash_matches": digest(request["prompt"]) == request["prompt_sha256"] == meta["prompt_sha256"],
        "output_hash_matches": digest(output) == meta["output_sha256"],
        "output_matches_final_event": bool(messages) and output.rstrip("\n") == messages[-1].rstrip("\n"),
        "one_successful_turn": len(completed) == 1 and completed[0]["usage"] == meta["usage"] and meta["status"] == "ok" and meta["exit_code"] == 0,
        "no_tools_compaction_or_turn_failure": not tools and not compactions and not failed and not meta["errors"] and not meta["tool_events"] and not meta["compaction_events"],
        "only_known_setup_diagnostics": all(i.get("message", "").startswith(allowed_diagnostics) for i in items if i.get("type") == "error"),
        "fresh_isolated_directory_configured": meta["fresh_session"] and meta["working_directory_contents"] == ["instructions.txt"] and "--ephemeral" in cli and "--ignore-user-config" in cli and "project_doc_max_bytes=0" in cli and "mcp_servers={}" in cli and 'web_search="disabled"' in cli,
        "no_target_hints_in_generic_instructions": not any(h.casefold() in request["instructions"].casefold() for h in ["Ethena", "M-01", "M-02", "FULL_RESTRICTED", "_owner", "_withdraw", "freeze", "冻结"]),
    }
    nodes, edges = unpack_tables(compact["nodes"]), unpack_tables(compact["edges"])
    ids = {r["id"] for r in nodes + edges} | {r[0] for r in compact["evidence"]["rows"]}
    # Raw fact/call IDs remain explicit attributes; accept them as shorthand.
    aliases = {n["fact_id"] for n in nodes if n["type"] == "fact"}
    aliases |= {n["call_binding"] for n in nodes if n["type"] == "call_site"}
    mentioned = set(re.findall(r"\b(?:F[SCBE]\d{2}|AA\d{2}|[DTHUPVGQZXYIMKOWJL]\d+|[SCBE]\d{2})\b", output))
    resolved = {short: old for old, short in mapping["original_to_compact"].items() if short in mentioned}
    result = {
        "all_integrity_checks_passed": all(checks.values()), "checks": checks,
        "encoding_validation": equivalent,
        "event_types": dict(Counter(e["type"] for e in events)),
        "item_types": dict(Counter(i["type"] for i in items)),
        "usage": meta["usage"],
        "citation_inventory": {
            "matched_compact_ids": sorted(mentioned & ids),
            "matched_fact_call_shorthand": sorted(mentioned & aliases),
            "unmatched_identifier_shaped_strings": sorted(mentioned - ids - aliases),
            "original_id_resolution": resolved,
            "note": "Literal membership only; relation correctness, shorthand/ranges, source use and claims require manual review.",
        },
        "hashes": {"original_graph": digest(original_text), "compact_graph": digest(text),
                   "instructions": digest(request["instructions"]), "prompt": digest(request["prompt"]), "output": digest(output)},
        "limits": "Read-only artifact/transport isolation and encoding audit, not a proof of blind evaluation, absence of pretraining knowledge, policy correctness or EVM exploitability.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["all_integrity_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
