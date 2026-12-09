"""Read-only check for the frozen 19-GT benchmark and its independent repeat."""
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


manifest = json.loads((HERE / "manifest.json").read_text())
results = json.loads((HERE / "results.json").read_text())
verification = json.loads((HERE / "verification.json").read_text())
for filename in ("results", "manifest"):
    assert digest(HERE / (filename + ".json")) == verification[filename + "_sha256"]
for field in ("registry_snapshot", "sampling_manifest"):
    assert digest(ROOT / manifest[field]) == manifest[field + "_sha256"]
targets = []
for sample in manifest["samples"]:
    assert digest(ROOT / sample["source"]) == sample["sha256"]
    targets.extend((sample["id"], name) for name in sample["entries"])
rows = results["rows"]
assert targets == [(row["id"], row["function"]) for row in rows]
assert len(verification["repeat_outcomes"]) == len(rows) == 21
for row, repeat in zip(rows, verification["repeat_outcomes"]):
    assert {k: row.get(k) for k in repeat} == repeat
    assert row["candidate"] == (row["function"] in results["candidates"][row["neutral"]])
    if row["candidate"]:
        assert row["exit"] == 0
counts = Counter(row.get("result") for row in rows)
alarm = "State variable modification without permission control."
assert counts == {None: 6, "unknown": 2, "Secure": 5, alarm: 8}
assert {r["id"] for r in rows if r.get("result") == alarm} == {9, 20, 21, 37, 39, 59, 65}
assert verification["cli_control_65_corrected_path"]["results"]["EAI_TokenERC20"] == alarm
assert verification["compiler_diagnostic_167"]["results"] == {"rescue": "Secure"}
print("Verified inputs, 21 entry outcomes, 7/19 GT hits, repeat and two controls.")
