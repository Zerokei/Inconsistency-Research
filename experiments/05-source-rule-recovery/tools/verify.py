"""Read-only verification of the saved run; never invokes a model. Run via uv."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.prompts import RULE_RECOVERY_INSTRUCTIONS


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def main():
    request = read_json(EXP / "requests/source-001.json")
    meta = read_json(EXP / "results/raw/source-001.meta.json")
    source = (EXP / "inputs/source.sol").read_text()
    output = (EXP / "results/raw/source-001.txt").read_text()
    events = [json.loads(line) for line in
              (EXP / "results/raw/source-001.events.jsonl").read_text().splitlines()]
    numbered = "\n".join(f"{n:04d} | {line}" for n, line in enumerate(source.splitlines(), 1))
    expected_prompt = "BEGIN SOURCE source.sol\n" + numbered + "\nEND SOURCE\n"
    items = [e["item"] for e in events if "item" in e]
    calls = [item for item in items
             if item.get("type") not in {"agent_message", "reasoning", "error"}]
    completed = [e for e in events if e.get("type") == "turn.completed"]
    failures = [e for e in events if e.get("type") in {"error", "turn.failed"}]
    # The CLI emits setup warnings as error items, before the final response. Preserve
    # them explicitly; do not confuse these isolation-setting warnings with a
    # failed inference, and reject any unrecognized diagnostic.
    diagnostics = [e["item"]["message"] for e in events
                   if e.get("item", {}).get("type") == "error"]
    expected_diagnostic_prefixes = (
        "Under-development features enabled: skip_host_skill_discovery.",
        "Code Mode is unavailable because code-mode host is disabled.",
        "Exceeded skills context budget. All skill descriptions were removed",
    )
    first_message = next(i for i, e in enumerate(events)
                         if e.get("item", {}).get("type") == "agent_message")
    messages = [item["text"] for e in events
                if e.get("type") == "item.completed"
                and (item := e.get("item", {})).get("type") == "agent_message"]
    checks = {
        "successful_status": meta["status"] == "ok" and meta["exit_code"] == 0,
        "source_matches_frozen_request": sha(source) == request["source_sha256"] == meta["source_sha256"],
        "source_matches_dataset": source == (ROOT / request["source_path"]).read_text(),
        "instructions_match_versioned_prompt": request["instructions"] == RULE_RECOVERY_INSTRUCTIONS,
        "instructions_hash_matches": sha(request["instructions"]) == request["instructions_sha256"] == meta["instructions_sha256"],
        "only_numbered_source_in_user_prompt": request["prompt"] == expected_prompt,
        "prompt_hash_matches": sha(expected_prompt) == request["prompt_sha256"] == meta["prompt_sha256"],
        "output_hash_matches": sha(output) == meta["output_sha256"],
        "output_matches_final_message": bool(messages) and output.rstrip("\n") == messages[-1].rstrip("\n"),
        "no_tool_events": not calls and not meta["tool_events"],
        "no_turn_failure": not failures and not meta["errors"],
        "only_recorded_setup_diagnostics": (
            all(message.startswith(expected_diagnostic_prefixes) for message in diagnostics)
            and all(i < first_message for i, e in enumerate(events)
                    if e.get("item", {}).get("type") == "error")
        ),
        "one_completed_turn_with_usage": len(completed) == 1 and completed[0]["usage"] == meta["usage"],
        "no_target_hints_in_instructions": not any(
            token.casefold() in request["instructions"].casefold()
            for token in ["Ethena", "M-01", "StakedUSDe", "FULL_RESTRICTED", "_owner", "_withdraw", "freeze", "冻结"]),
    }
    result = {
        "all_passed": all(checks.values()), "checks": checks,
        "source_sha256": sha(source), "instructions_sha256": sha(request["instructions"]),
        "prompt_sha256": sha(expected_prompt), "output_sha256": sha(output),
        "criteria_sha256_at_verification": sha((EXP / "evaluation/criteria.json").read_text()),
        "event_types": dict(Counter(e["type"] for e in events)),
        "item_types": dict(Counter(item["type"] for item in items)),
        "setup_diagnostics": diagnostics,
        "usage": meta["usage"],
        "scope": "Artifact and event verification; does not establish absence of pretraining knowledge or semantic correctness.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
