"""Split the deep-review report into translation chunks at ## / ### boundaries.

Chunks are exact line-slices so concatenating them reproduces the original.
Backs up the (English-mixed) original, writes chunks under deep-review-2026-05-29/zh_chunks/.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
DOC = ROOT / "experiments/01-baseline/docs/failure-analysis/2026-05-29-fn-fp-deep-review.md"
DIR = ROOT / "experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29"
CHUNKS = DIR / "zh_chunks"

text = DOC.read_text()
# backup the English-mixed original
(DIR / "report-en-mixed.md").write_text(text)

lines = text.split("\n")
# boundary = any heading line of depth 1-3
bounds = [i for i, ln in enumerate(lines) if re.match(r"^#{1,3} ", ln)]
if not bounds or bounds[0] != 0:
    bounds = [0] + bounds
bounds = sorted(set(bounds))
bounds.append(len(lines))

CHUNKS.mkdir(exist_ok=True)
for f in CHUNKS.glob("*.md"):
    f.unlink()

n = 0
for k in range(len(bounds) - 1):
    chunk = "\n".join(lines[bounds[k]:bounds[k + 1]])
    (CHUNKS / f"{k:03d}.md").write_text(chunk)
    n += 1

# sanity: reconcatenation equals original
recon = "\n".join((CHUNKS / f"{k:03d}.md").read_text() for k in range(n))
assert recon == text, "chunk reconcat mismatch!"
print(f"chunks: {n}  (reconcat OK)")
print("first heading of each chunk:")
for k in range(n):
    head = (CHUNKS / f"{k:03d}.md").read_text().split("\n", 1)[0]
    print(f"  {k:03d}: {head[:70]}")
