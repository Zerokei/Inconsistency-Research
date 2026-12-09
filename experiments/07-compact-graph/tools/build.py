"""Freeze a complete, reversible compact graph. No model calls or label reads."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.analysis.compact_graph import build_compact, render_compact, sha_bytes, validate_compact

SOURCE = ROOT / "docs/analysis/2026-10-19-ethena-source-facts/semantic-graph.json"


def save_frozen(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() != text:
        raise ValueError(f"Frozen artifact differs: {path.relative_to(ROOT)}")
    path.write_text(text)


def main():
    original_bytes = SOURCE.read_bytes()
    original = json.loads(original_bytes)
    compact, mapping = build_compact(original, sha_bytes(original_bytes))
    text = render_compact(compact)
    validation = validate_compact(original, compact, mapping)
    if not validation["all_passed"]:
        raise ValueError(json.dumps(validation["checks"]))
    mapping["compact_sha256"] = sha_bytes(text.encode())
    validation.update({
        "source_path": str(SOURCE.relative_to(ROOT)),
        "original_sha256": sha_bytes(original_bytes),
        "compact_sha256": sha_bytes(text.encode()),
        "original_bytes": len(original_bytes), "compact_bytes": len(text.encode()),
        "character_reduction_percent": round(100 * (1 - len(text) / len(original_bytes.decode())), 4),
        "selection": "None: all nodes, edges, facts, comments, source spans, attributes and metadata retained.",
        "input_access": "Only the complete original semantic graph; no reports, labels, fixes, facts file or model outputs.",
    })
    save_frozen(EXP / "inputs/semantic-graph.compact.json", text)
    save_frozen(EXP / "provenance/id-map.json", json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
    save_frozen(EXP / "results/compact-validation.json", json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: validation[k] for k in [
        "all_passed", "original_bytes", "compact_bytes", "character_reduction_percent", "retained",
    ]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
