"""Replay the frozen offline cohort; compare the independent queue, review, and scoring outputs."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from direct_debit import HERE, authorize, queue

ROOT = HERE.parents[1]
ORACLE = HERE.parent / "69-token-debit-census/checks.json"
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compile_sample(sample, manifest, registry):
    case = registry[sample["case_id"]]
    source = ROOT / sample["source"]
    record, = (r for r in case["source_files"] if r["path"] == sample["source"])
    raw = source.read_bytes()
    require(record["sha256"] == sample["sha256"] == sha(raw), "Source hash mismatch")
    require(record.get("target_scope") == sample["target_scope"], "Registry scope mismatch")
    scope = require_scope_coverage(raw, sample["target_scope"])
    sections = (scope or {}).get("dependency_only_sections", [])
    require(all(sample["host"] not in r["contracts"] for r in sections), "Dependency host")
    req = dict(source=raw.decode(), compiler_version=sample["compiler"].split("+")[0], bounds=manifest["bounds"],
               target=dict(contract=sample["host"], function=sample["function"], signature=sample["signature"]))
    run = subprocess.run(["node", HERE / "extract.cjs"], input=json.dumps(req), text=True,
                         stdout=subprocess.PIPE, check=True)
    packet = json.loads(run.stdout)
    ir = packet["ir"]
    entry = ir["entry"]["evidence"]
    require(packet["compiler"] == sample["compiler"] and ir["entry"]["signature"] == sample["signature"]
            and ir["entry"]["host"] == sample["host"] and entry["source_sha256"] == sample["sha256"], "Entry mismatch")
    require(all(entry["end_line"] < r["start_line"] or entry["start_line"] > r["end_line"]
                for r in sections), "Entry intersects a dependency section")
    snapshot = queue(ir)
    return snapshot, authorize(ir, snapshot)


def matches(holder, owner):
    if owner == "@caller":
        return holder["kind"] == "entry_sender" and holder["origins"] == ["sender:entry"]
    if owner == "@origin":
        return holder["kind"] == "member" and holder["text"] == "tx.origin"
    if owner.startswith("@value:"):
        return (holder["kind"] in ("state_read", "state_constant") and holder["text"] == owner[7:]
                and any(o.startswith("state:") for o in holder["origins"]))
    return (holder["kind"] == "entry_parameter" and holder["text"] == owner and
            len(holder["origins"]) == 1 and holder["origins"][0].startswith("parameter:"))


def score(pairs, checks, adjudications):
    # Oracle only enters after every source-to-IR and authorization pass has finished.
    by_key = {(q["entry"]["source"]["source_sha256"], q["entry"]["host"], q["entry"]["signature"].split("(")[0]):
              (q, r) for q, r in pairs}
    require(len(by_key) == len(checks) == len(pairs), "Unique entry count differs")
    rows = []
    for c in checks:
        q, review = by_key.pop((c["sha"], c["contract"], c["entry"]))
        src = q["entry"]["source"]
        require(src["start_line"] <= c["line"] <= src["end_line"], "Historical entry location mismatch")
        states = {r["effect"]: r["status"] for r in review["judgments"]}
        sites = q["self_debits"] if c["kind"] == "self" else q["candidates"]
        found = [r for r in sites if matches(r["holder"], c["owner"]) and
                 r["source"]["source_sha256"] == c["sha"] and r["source"]["start_line"] in c["debit_lines"]]
        lines = {r["source"]["start_line"] for r in found}
        full = bool(lines) and lines == set(c["debit_lines"])
        matched = sorted({states.get(r["effect"], "self") for r in found})
        if c["kind"] == "upstream":
            result = "no_local_candidate" if not q["candidates"] else "candidate"
        elif not full:
            result = "missing_site"
        elif "alert" in matched:
            result = "alert"
        elif "review" in matched:
            result = "review"
        else:
            result = matched[0]
        additional = [r for r in q["candidates"] if states[r["effect"]] == "alert" and r not in found]
        corroborated = []
        for a in adjudications:
            if (c["sha"], c["contract"], c["entry"]) != (a["sha"], a["host"], a["entry"]):
                continue
            ref = (ROOT / a["reference"]).read_bytes()
            require(c["id"] == a["id"] and c["kind"] == "gt" and a["decision"] == "same_target_root" and
                    sha(ref) == a["reference_sha256"] and
                    any(f["id"] == a["finding"] for f in json.loads(ref)["findings"]), "Adjudication mismatch")
            corroborated.extend(r for r in additional if r["source"]["start_line"] in a["lines"]
                                and matches(r["holder"], a["holder"]))
        rows.append(dict(id=c["id"], kind=c["kind"], host=c["contract"], entry=c["entry"], owner=c["owner"],
                         expected=c["debit_lines"], matched=sorted(lines), candidate_count=len(q["candidates"]),
                         self_count=len(q["self_debits"]), truncated=q["truncated"], effect_statuses=matched,
                         named_effect_result=result,
                         verified_sibling_lines=sorted({r["source"]["start_line"] for r in corroborated}),
                         pending_alert_lines=sorted({r["source"]["start_line"] for r in additional if r not in corroborated}),
                         entry_target_hit=c["kind"] == "gt" and (result == "alert" or bool(corroborated))))
    require(not by_key, "Unscored entry")
    gt = [r for r in rows if r["kind"] == "gt"]
    groups = {i: [r for r in gt if r["id"] == i] for i in sorted({r["id"] for r in gt})}
    tp = sum(r["entry_target_hit"] for r in gt)
    fp = sum(r["named_effect_result"] == "alert" for r in rows if r["kind"] != "gt")
    return dict(target_entries=len(gt), target_mechanisms=len(groups),
                entry_metrics=dict(TP=tp, Other_TP=0, FP=fp, FN=len(gt)-tp,
                                   pending=sum(bool(r["pending_alert_lines"]) for r in rows)),
                mechanisms_alerted_on_every_entry=sum(all(r["entry_target_hit"] for r in group)
                                                      for group in groups.values()),
                entries_with_all_named_sites=sum(r["matched"] == r["expected"] for r in gt),
                mechanisms_with_all_named_sites=sum(all(r["matched"] == r["expected"] for r in group)
                                                     for group in groups.values()),
                entries_alerted_on_named_site=sum(r["named_effect_result"] == "alert" for r in gt),
                mechanisms_alerted_on_all_entries=sum(all(r["named_effect_result"] == "alert" for r in group)
                                                      for group in groups.values()),
                controls=dict(Counter(r["named_effect_result"] for r in rows if r["kind"] not in ("gt", "upstream"))),
                rows=rows)


def main(output):
    manifest = json.loads((HERE / "manifest.json").read_text())
    for rel, expected in manifest["implementation_sha256"].items():
        require(sha((ROOT / rel).read_bytes()) == expected, f"Implementation changed: {rel}")
    data = gzip.decompress((HERE / manifest["registry"]).read_bytes())
    require(sha(data) == manifest["registry_sha256"], "Registry snapshot mismatch")
    registry = json.loads(data)
    require(registry["registry_version"] == manifest["registry_version"], "Registry version mismatch")
    cases = {c["case_id"]: c for c in registry["cases"]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        pairs = list(pool.map(lambda s: compile_sample(s, manifest, cases), manifest["samples"]))
    oracle = ORACLE.read_bytes()
    require(sha(oracle) == manifest["oracle_sha256"], "Oracle changed")
    decisions = (HERE / "sibling-adjudication.json").read_bytes()
    require(sha(decisions) == manifest["sibling_adjudication_sha256"], "Sibling adjudication changed")
    evaluation = score(pairs, json.loads(oracle), json.loads(decisions))
    files = {"candidates.json": [q for q, _ in pairs], "reviews.json": [r for _, r in pairs],
             "evaluation.json": evaluation}
    artifacts = {name: (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode() for name, v in files.items()}
    if output:
        output.mkdir(parents=True, exist_ok=True)
        require(all(not (output / name).exists() for name in artifacts), "Output file already exists")
        for name, raw in artifacts.items():
            with (output / name).open("xb") as f:
                f.write(raw)
    else:
        for name, raw in artifacts.items():
            require(raw == (HERE / name).read_bytes(), "Frozen output differs: " + name)
    print(json.dumps({k: v for k, v in evaluation.items() if k != "rows"}, ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output-dir", type=Path)
    main(cli.parse_args().output_dir)
