"""Reassemble the Chinese deep-review report from the translation workflow output.

Usage: uv run python -m src.analysis.reassemble_zh_report <workflow_output_file>
Falls back to the original English chunk for any missing translation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
DIR = ROOT / "experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29"
CHUNKS = DIR / "zh_chunks"
DOC = ROOT / "experiments/01-baseline/docs/failure-analysis/2026-05-29-fn-fp-deep-review.md"


def strip_fence(t: str) -> str:
    """Drop a stray ```markdown ... ``` wrapper if an agent added one."""
    s = t.strip()
    if s.startswith("```"):
        nl = s.find("\n")
        if nl != -1 and s.rstrip().endswith("```"):
            s = s[nl + 1: s.rstrip().rfind("```")].rstrip()
    return s


def strip_preamble(t: str) -> str:
    """Every chunk begins with a heading by construction; if an agent prepended
    a chatty preamble ("This is already Chinese, I'll output it unchanged"),
    discard everything before the first heading line."""
    lines = t.split("\n")
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("#"):
            return "\n".join(lines[i:])
    return t


def main() -> None:
    out_path = Path(sys.argv[1])
    d = json.loads(out_path.read_text())
    res = d["result"] if "result" in d else d
    tr = {int(k): v for k, v in res["translations"].items()}
    n = res["n"]
    missing = res.get("missing", [])

    parts = []
    used_fallback = []
    for i in range(n):
        if i in tr and tr[i] and tr[i].strip():
            parts.append(strip_preamble(strip_fence(tr[i])))
        else:
            parts.append((CHUNKS / f"{i:03d}.md").read_text())
            used_fallback.append(i)

    DOC.write_text("\n\n".join(parts).rstrip() + "\n")
    print(f"Wrote {DOC.relative_to(ROOT)}  ({DOC.stat().st_size} bytes)")
    print(f"chunks: {n} | workflow-missing: {missing} | fallback-to-english: {used_fallback}")


if __name__ == "__main__":
    main()
