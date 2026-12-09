"""Offline, fixed-tokenizer text counts; not claimed as GPT-6 native counts.

Run with uv run --with tiktoken==0.9.0 python .../count_tokens.py.
Provider-reported complete request counts are recorded separately after inference.
"""
from importlib.metadata import version
import json
from pathlib import Path
import tiktoken

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]


def main():
    encoding = tiktoken.get_encoding("o200k_base")
    original_path = ROOT / "docs/analysis/2026-10-19-ethena-source-facts/semantic-graph.json"
    compact_path = EXP / "inputs/semantic-graph.compact.json"
    original, compact = original_path.read_text(), compact_path.read_text()
    variants = {
        "original_pretty_json": original,
        "original_whitespace_minified_json": json.dumps(json.loads(original), ensure_ascii=False, separators=(",", ":")),
        "complete_compact_graph": compact,
    }
    rows = {name: {"characters": len(text), "utf8_bytes": len(text.encode()),
                   "tokens": len(encoding.encode(text, disallowed_special=()))} for name, text in variants.items()}
    result = {
        "tokenizer": {"package": "tiktoken", "version": version("tiktoken"), "encoding": "o200k_base",
                      "scope": "Graph text only, no instructions, wrappers or hidden/runtime messages.",
                      "native_gpt6_tokenizer_claim": False},
        "artifacts": rows,
        "token_reduction_vs_original_percent": round(100 * (1 - rows["complete_compact_graph"]["tokens"] / rows["original_pretty_json"]["tokens"]), 4),
        "token_reduction_vs_minified_percent": round(100 * (1 - rows["complete_compact_graph"]["tokens"] / rows["original_whitespace_minified_json"]["tokens"]), 4),
    }
    target = EXP / "results/token-counts.offline.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and json.loads(target.read_text()) != result:
        raise ValueError("Saved tokenizer comparison differs")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
