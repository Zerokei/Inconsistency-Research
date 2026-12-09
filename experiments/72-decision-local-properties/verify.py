"""Verify experiment 72's frozen delivery and rescore archived answers offline."""
import hashlib
import json
from pathlib import Path

from run import build_manifest
from score import score

HERE = Path(__file__).resolve().parent


def verify():
    archive = json.loads((HERE / "archive.json").read_bytes())
    for name, expected in archive["sha256"].items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Archive mismatch: {name}")
    if build_manifest()[0] != json.loads((HERE / "manifest.json").read_bytes()):
        raise ValueError("Benchmark request or registry identity changed")
    actual = score(HERE)
    saved = json.loads((HERE / "score.json").read_bytes())
    for record in [actual, saved]:
        record.pop("run_dir", None)
    if actual != saved:
        raise ValueError("Archived responses no longer reproduce the score")
    for filename, requests_dir, key in [
        ("manifest.json", "responses", "item_id"),
        ("shadow-input.json", "shadow-responses", "id"),
    ]:
        plan = json.loads((HERE / filename).read_bytes())["requests"]
        expected = {f"{r[key]}--{r['order']}.json": r["sha256"] for r in plan}
        responses = {p.name: json.loads(p.read_bytes())["request_sha256"] for p in (HERE / requests_dir).glob("*.json")}
        if expected != responses:
            raise ValueError(f"Request and response identity mismatch: {filename}")
    print(f"Verified {len(archive['sha256'])} artifacts and rescored the frozen model answers.")


if __name__ == "__main__":
    verify()
