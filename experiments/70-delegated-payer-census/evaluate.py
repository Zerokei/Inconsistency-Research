"""Post-scan, line-bound evaluation of seven historical mechanisms and controls."""
from collections import defaultdict
import json


def evaluate(entries, path):
    oracle = json.loads(path.read_text())
    mechanism_entries = defaultdict(list)
    results = {}
    for row in oracle["cases"] + oracle["controls"]:
        source_hash = row["source"]["sha256"]
        entry = entries.get((row["project"], source_hash, row["declaration"], row["entry"]["definition_line"]))
        selected = bool(entry and any(f["payer"].startswith("#") for f in entry["effects"]))
        checks = []
        for effect in row["effects"]:
            payer = effect["payer_path"]
            if payer in {"msg.sender", "_msgSender()"}:
                payer = "@caller"
            line = effect["site_line"]
            matched = [] if entry is None else [
                f for f in entry["effects"] if f["payer"] == payer and
                (f["site"] == line or line in f["via"])
            ]
            checks.append(dict(requested_site=line, expected_payer=payer, witnessed=bool(matched),
                               forms=sorted({f["form"] for f in matched})))
        covered = selected and all(c["witnessed"] for c in checks)
        if row in oracle["cases"]:
            mechanism_entries[row["mechanism_id"]].append(covered)
        results[row["id"]] = dict(entry_found=entry is not None, selected=selected,
                                  checks=checks, all_effects_matched=all(c["witnessed"] for c in checks))
    assert set(mechanism_entries) == {4,8,26,55,77,95,166}
    return dict(per_entry=results, per_mechanism={k:all(v) for k,v in mechanism_entries.items()},
                strict_entry_matches=sum(sum(v) for v in mechanism_entries.values()),
                expected_entries=sum(map(len, mechanism_entries.values())))
