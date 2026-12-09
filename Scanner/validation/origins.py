"""Verify the pinned source and product hashes without executing a detector."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def verify(repository):
    product = Path(__file__).resolve().parents[1] / "scanner"
    originals = repository / "experiments"
    budget = json.loads((product / "config/taint-budget.json").read_bytes())["max_output_tokens"]
    research_budget = runpy.run_path(str(originals / "_shared/src/detection/taint_budget.py"))
    assert type(budget) is int and budget == research_budget["MAX_OUTPUT_TOKENS"], "Taint output budget"
    files = json.loads((product / "rule-sources.json").read_bytes())
    for name, record in files.items():
        path = product / name
        if not path.is_file():
            path = product / "rules" / name
        assert fingerprint(path) == record["port_sha256"], name
        assert fingerprint(originals / record["source"]) == record["original_sha256"], record["source"]
    catalog = json.loads((product / "catalog.json").read_bytes())
    for row in catalog:
        for source, expected in row["source_sha256"].items():
            assert fingerprint(originals / source) == expected, source
    print(f"Checked {len(files)} ported files and the source pins for all {len(catalog)} detectors.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repository", type=Path)
    verify(cli.parse_args().repository.resolve())
