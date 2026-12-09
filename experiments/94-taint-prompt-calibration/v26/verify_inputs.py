"""Compare archived review lines to the registry 204 source identities in experiment 86."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trial import HERE, OLD, digest, read, requests


def verify(version="v26"):
    inventory_dir = HERE.parent / "86-full-detector-e2e"
    inventory = read(inventory_dir / "inventory.json")
    source_manifest = read(inventory_dir / "manifest.json")
    manifest = read(HERE / version / "manifest.json")
    baseline = read(OLD / "manifest.json")
    assert manifest["registry_version"] == 204
    assert manifest["registry_sha256"] == source_manifest["registry_sha256"]["204"]
    assert manifest["baseline_manifest_sha256"] == digest((OLD / "manifest.json").read_bytes())

    cohort = set(manifest["requests"])
    assert len(cohort) == 126 and cohort == baseline["requests"].keys()
    source_ids = {h for k in cohort for h in [inventory[k]["source"], *(s for s, _ in inventory[k]["refs"])]}
    sources = {}
    for h in source_ids:
        source = HERE.parents[1] / source_manifest["source_hashes"][h]
        raw = source.read_bytes()
        assert digest(raw) == h and h[:10] not in sources
        sources[h[:10]] = raw.decode().splitlines()

    seen = set()
    answers = Counter()
    used_sources = set()
    entries = set()
    for key, task, wire in requests():
        assert key not in entries and digest(wire) == baseline["requests"][key]["body_sha256"]
        entries.add(key)
        for doc in task["documents"]:
            file_id = doc["file"]
            used_sources.add(file_id)
            for line in doc["lines"]:
                number, code = line.split(" ", 1)
                location = (file_id, int(number), code)
                if location in seen:
                    continue
                seen.add(location)
                assert 1 <= int(number) <= len(sources[file_id])
                original = sources[file_id][int(number) - 1].strip()
                if original == code:
                    answers["exact"] += 1
                else:
                    suffix = original[len(code):].lstrip()
                    comment_only = suffix.startswith("//") or (suffix.startswith("/*") and suffix.partition("*/")[2].strip() == "")
                    assert original.startswith(code) and comment_only, location[:2]
                    answers["trailing_comment"] += 1
    assert entries == cohort and used_sources == sources.keys()
    return {"entries": len(entries), "sources": len(sources), "visible_lines": dict(answers)}


if __name__ == "__main__":
    print(verify())
