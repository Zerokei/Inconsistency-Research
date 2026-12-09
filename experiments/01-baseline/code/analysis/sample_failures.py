"""Deterministic sampling of FN/FP/delta cases from baseline eval outputs.

Produces:
  - experiments/01-baseline/docs/failure-analysis/2026-04-20-baseline-failure-sampling.json : manifest with seeds & ranks
  - Returns card data in memory so a companion rendering step can emit markdown.

Sampling contract:
  - Per (cell, bucket) we enumerate every (entry_idx, item_idx) in insertion order,
    shuffle under a fixed seed, and take the first N.
  - "rank" = position in the shuffled list (0-based). Re-running with the same seed
    and sampling N+K keeps the first N items identical — future extension safe.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
EVAL_DIR = ROOT / "experiments/01-baseline/results/eval"
RAW_DIR = ROOT / "experiments/01-baseline/results/raw"
OUT_DIR = ROOT / "experiments/01-baseline/docs/failure-analysis"

SEED = 20260420

CELLS = {
    "claude-lenient": {
        "model": "claude-opus-4.7",
        "rubric": "lenient",
        "eval_path": EVAL_DIR / "claude-opus-4.7_lenient.json",
    },
    "claude-strict": {
        "model": "claude-opus-4.7",
        "rubric": "strict",
        "eval_path": EVAL_DIR / "claude-opus-4.7_strict.json",
    },
    "codex-lenient": {
        "model": "gpt-codex-5.3",
        "rubric": "lenient",
        "eval_path": EVAL_DIR / "gpt-codex-5.3_lenient.json",
    },
    "codex-strict": {
        "model": "gpt-codex-5.3",
        "rubric": "strict",
        "eval_path": EVAL_DIR / "gpt-codex-5.3_strict.json",
    },
}

FN_PER_CELL = 15
FP_PER_CELL = 20
DELTA_PER_MODEL = 10


def raw_report_path(audit_id: str, model: str) -> str:
    return f"experiments/01-baseline/results/raw/{audit_id}/{model}.txt"


def enumerate_items(entries: list[dict], bucket: str) -> list[dict]:
    items = []
    for ei, entry in enumerate(entries):
        for ii, it in enumerate(entry.get(bucket, [])):
            items.append({
                "entry_idx": ei,
                "item_idx": ii,
                "audit_id": entry["audit_id"],
                "dataset": entry["audit_id"].split("/", 1)[0],
                "item": it,
            })
    return items


def sample_cell(cell_name: str, cell_cfg: dict, fn_n: int, fp_n: int) -> dict:
    data = json.loads(cell_cfg["eval_path"].read_text())
    entries = data["entries"]

    out = {"fn": [], "fp": []}
    for bucket, n in (("fn", fn_n), ("fp", fp_n)):
        pool = enumerate_items(entries, bucket)
        rng = random.Random(f"{SEED}-{cell_name}-{bucket}")
        ranked = list(range(len(pool)))
        rng.shuffle(ranked)
        take = min(n, len(pool))
        for rank_pos in range(take):
            orig_idx = ranked[rank_pos]
            item = pool[orig_idx]
            card = {
                "cell": cell_name,
                "model": cell_cfg["model"],
                "rubric": cell_cfg["rubric"],
                "bucket": bucket,
                "rank": rank_pos,
                "pool_size": len(pool),
                "audit_id": item["audit_id"],
                "dataset": item["dataset"],
                "entry_idx": item["entry_idx"],
                "item_idx": item["item_idx"],
                "eval_json": str(cell_cfg["eval_path"].relative_to(ROOT)),
                "raw_report": raw_report_path(item["audit_id"], cell_cfg["model"]),
                "payload": item["item"],
            }
            out[bucket].append(card)
    return out


def find_delta_samples(model: str, lenient_cell: str, strict_cell: str, n: int) -> list[dict]:
    """Delta = vuln that strict marked FN but lenient marked TP for SAME audit."""
    len_data = json.loads(CELLS[lenient_cell]["eval_path"].read_text())
    str_data = json.loads(CELLS[strict_cell]["eval_path"].read_text())

    len_by_audit = {e["audit_id"]: e for e in len_data["entries"]}
    str_by_audit = {e["audit_id"]: e for e in str_data["entries"]}

    candidates = []
    for audit_id, str_entry in str_by_audit.items():
        len_entry = len_by_audit.get(audit_id)
        if not len_entry:
            continue
        strict_fn_ids = {fn["vuln_id"] for fn in str_entry.get("fn", [])}
        lenient_tp_ids = {tp["vuln_id"] for tp in len_entry.get("tp", [])}
        for vuln_id in strict_fn_ids & lenient_tp_ids:
            strict_fn = next(fn for fn in str_entry["fn"] if fn["vuln_id"] == vuln_id)
            lenient_tp = next(tp for tp in len_entry["tp"] if tp["vuln_id"] == vuln_id)
            candidates.append({
                "audit_id": audit_id,
                "dataset": audit_id.split("/", 1)[0],
                "vuln_id": vuln_id,
                "strict_fn_reasoning": strict_fn.get("reasoning", ""),
                "lenient_tp_reasoning": lenient_tp.get("reasoning", ""),
                "lenient_matched_ids": lenient_tp.get("matched_finding_ids", []),
            })

    rng = random.Random(f"{SEED}-{model}-delta")
    ranked = list(range(len(candidates)))
    rng.shuffle(ranked)
    take = min(n, len(candidates))
    out = []
    for rank_pos in range(take):
        c = candidates[ranked[rank_pos]]
        c["cell_pair"] = f"{lenient_cell} vs {strict_cell}"
        c["model"] = CELLS[lenient_cell]["model"]
        c["raw_report"] = raw_report_path(c["audit_id"], CELLS[lenient_cell]["model"])
        c["rank"] = rank_pos
        c["pool_size"] = len(candidates)
        out.append(c)
    return out


def main() -> None:
    manifest: dict[str, Any] = {
        "seed": SEED,
        "per_cell_fn": FN_PER_CELL,
        "per_cell_fp": FP_PER_CELL,
        "per_model_delta": DELTA_PER_MODEL,
        "cells": {},
        "delta": {},
        "pool_sizes": {},
    }

    for cell_name, cell_cfg in CELLS.items():
        out = sample_cell(cell_name, cell_cfg, FN_PER_CELL, FP_PER_CELL)
        manifest["cells"][cell_name] = out
        manifest["pool_sizes"][cell_name] = {
            "fn": out["fn"][0]["pool_size"] if out["fn"] else 0,
            "fp": out["fp"][0]["pool_size"] if out["fp"] else 0,
        }

    manifest["delta"]["claude"] = find_delta_samples(
        "claude", "claude-lenient", "claude-strict", DELTA_PER_MODEL
    )
    manifest["delta"]["codex"] = find_delta_samples(
        "codex", "codex-lenient", "codex-strict", DELTA_PER_MODEL
    )
    manifest["delta_pool_sizes"] = {
        "claude": manifest["delta"]["claude"][0]["pool_size"] if manifest["delta"]["claude"] else 0,
        "codex": manifest["delta"]["codex"][0]["pool_size"] if manifest["delta"]["codex"] else 0,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "2026-04-20-baseline-failure-sampling.json"
    out_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    total_fn = sum(len(c["fn"]) for c in manifest["cells"].values())
    total_fp = sum(len(c["fp"]) for c in manifest["cells"].values())
    total_delta = sum(len(v) for v in manifest["delta"].values())
    print(f"Wrote {out_path.relative_to(ROOT)}")
    print(f"FN: {total_fn}, FP: {total_fp}, Delta: {total_delta}")
    print("Pool sizes:", manifest["pool_sizes"])
    print("Delta pool sizes:", manifest["delta_pool_sizes"])


if __name__ == "__main__":
    main()
