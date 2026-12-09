"""Compare frozen graph encodings and saved provider usage. No model calls."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]


def main():
    old = json.loads((ROOT / "experiments/06-graph-authorization/results/raw/graph-002.meta.json").read_text())
    new = json.loads((EXP / "results/raw/compact-001.meta.json").read_text())
    offline = json.loads((EXP / "results/token-counts.offline.json").read_text())
    if old["status"] != "ok" or new["status"] != "ok":
        raise ValueError("Only compare completed, preserved runs")
    result = {
        "offline_graph_text_counts": offline,
        "provider_complete_request_counts": {
            "scope": "CLI/server-reported complete input, including generic instructions, wrappers and runtime overhead; cached input remains part of total input.",
            "original_graph": {"experiment": "06-graph-authorization", "sample": "graph-002", "usage": old["usage"], "latency_seconds": old["latency_seconds"]},
            "compact_graph": {"experiment": "07-compact-graph", "sample": "compact-001", "usage": new["usage"], "latency_seconds": new["latency_seconds"]},
            "input_token_reduction_percent": round(100 * (1 - new["usage"]["input_tokens"] / old["usage"]["input_tokens"]), 4),
            "original_divided_by_compact": round(old["usage"]["input_tokens"] / new["usage"]["input_tokens"], 4),
            "same_model": old["model"] == new["model"],
            "same_reasoning_effort": old["reasoning_effort"] == new["reasoning_effort"],
            "same_analysis_instructions": old["instructions_sha256"] == new["instructions_sha256"],
            "transport_difference": "Original graph used two data parts across base instructions/user input; compact graph uses one user input. Compact input also contains a format reader. Both include the complete graph semantics and original source evidence.",
        },
        "limits": "Offline encoding counts and provider usage are separate measures. One draw per encoding, no timing/cost/quality generalization, no inference that short IDs or column tables independently caused any finding difference.",
    }
    target = EXP / "results/token-comparison.json"
    if target.exists() and json.loads(target.read_text()) != result:
        raise ValueError("Saved comparison differs")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result["provider_complete_request_counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
