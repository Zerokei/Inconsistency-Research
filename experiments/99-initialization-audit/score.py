"""Reconcile frozen offline model responses with manually adjudicated source claims."""
import argparse
import gzip
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from freeze import HERE, ROOT, read, digest, save


def reconcile():
    fixed = HERE / "syntax-fix"
    delta = fixed / "delta"
    baseline = read(HERE / "manifest.json")
    frozen_registry = gzip.decompress((HERE / "registry-213.json.gz").read_bytes())
    assert sha256(frozen_registry).hexdigest() == baseline["registry_sha256"]
    for name, expected in baseline["evaluation_inputs"].items():
        assert digest(ROOT / name) == expected
    for directory in (HERE, HERE / "budget-replay", delta):
        manifest = read(directory / "manifest.json")
        for name, expected in manifest["artifacts"].items():
            file = directory / name
            assert digest(file if file.exists() else HERE / name) == expected
    for name, expected in read(delta / "manifest.json")["updated"].items():
        assert digest(fixed / name) == expected
    scope = read(fixed / "scope.json")
    for unit in scope["units"]:
        assert all(digest(ROOT / name) == unit["sha"] for name in unit["paths"])
    original = read(HERE / "inputs.json")
    tasks = read(fixed / "inputs.json")
    changed = read(delta / "inputs.json")
    assert changed == {k: v for k, v in tasks.items() if original.get(k) != v}
    replay = HERE / "budget-replay"
    assert all(original[k] == v for k, v in read(replay / "inputs.json").items())

    oracle = read(HERE / "oracle.json")
    lookup = {(f["case_id"], f["finding_id"]): f["mechanism"] for f in oracle}
    reviews = read(HERE / "adjudications.json")
    entries = read(fixed / "entries.json")
    hit, offered, seen, roots = set(), set(), set(), set()
    source, deployment, alert_status = Counter(), Counter(), Counter()
    matrix = []
    for entry in entries:
        for site in entry["instances"]:
            key = site["taskKey"]
            assert key not in seen
            seen.add(key)
            directory = delta if key in changed else replay if (replay / "receipts" / (key + ".json")).exists() else HERE
            receipt = directory / "receipts" / (key + ".json")
            raw = read(receipt)
            assert raw["status"] == "completed"
            response = raw["response"]
            texts = [c["text"] for msg in response["output"] for c in msg.get("content", []) if c["type"] == "output_text"]
            j = json.loads("".join(texts))
            assert j == raw["judgment"]
            # Reconstruct the exact request byte order used by the frozen runner.
            fields = response["text"]["format"]["schema"]
            properties = {}
            for name in fields["required"]:
                prop = fields["properties"][name]
                properties[name] = dict(type=prop["type"], **{k:v for k,v in prop.items() if k != "type"})
            schema = dict(type="object", properties=properties, required=fields["required"], additionalProperties=False)
            m = read(directory / "manifest.json")
            request = dict(model=m["model"], reasoning={"effort":m["effort"]}, tools=[], store=False,
                           max_output_tokens=m["output_cap"], instructions=(directory / "prompt.txt").read_text(),
                           input=json.dumps(tasks[key], ensure_ascii=False),
                           text={"format":dict(type="json_schema",name="initialization_audit",strict=True,schema=schema)})
            assert sha256(json.dumps(request,ensure_ascii=False).encode()).hexdigest() == raw["request_sha256"]
            refs = {(f["case_id"], f["finding_id"]) for f in oracle if any(
                r["path"] in site["paths"] and r.get("contract") == site["contract"]
                and (r.get("function") or "").split("(")[0] == site["fn"] and r["role"] in ("root_cause", "entry_point")
                for r in f["refs"])}
            offered.update(refs)
            source[j["source"]] += 1
            deployment[j["deployment"]] += 1
            assert (j["source"] == "gap") == (key in reviews)
            disposition = reviews.get(key, {})
            if disposition:
                status = disposition["status"]
                alert_status[status] += 1
                if status == "hit":
                    matches = {tuple(x) for x in disposition["findings"]}
                    assert matches and matches <= refs
                    hit.update(matches)
                elif status in ("unverified", "fp", "partial"):
                    for path in site["paths"]:
                        roots.add((status, Path(path).parts[2], disposition["root"]))
            matrix.append(dict(task=key,receipt=str(receipt.relative_to(HERE)),sha256=digest(receipt),
                               source=j["source"],deployment=j["deployment"],candidate_refs=sorted(refs),
                               **disposition))
    assert seen == tasks.keys() and reviews.keys() <= seen
    counts = Counter(r[0] for r in roots)
    tp = len(hit)
    missed = set(lookup) - hit
    assert len(lookup) == 49 and len(set(lookup.values())) == 33
    score = dict(projects=len(scope["projects"]),source_units=len(scope["units"]),entries=len(entries),
                 projects_with_candidates=len({e["project"] for e in entries}),tasks=len(tasks),
                 source=source,deployment=deployment,alert_tasks=alert_status,unmatched_claims_by_case=counts,
                 static_mechanisms=len({lookup[g] for g in offered}),static_findings=len(offered),
                 hit_mechanisms=len({lookup[g] for g in hit}),hit_findings=tp,missed_findings=len(missed),
                 mechanism_misses=sorted(set(lookup.values())-{lookup[g] for g in hit}),
                 recall=tp/len(lookup),
                 closed_reference_precision=tp/(tp+len(roots)),
                 resolved_precision=tp/(tp+counts["fp"]+counts["partial"]),
                 missed_ids=sorted(missed),unique_unmatched=sorted(roots))
    return matrix, score

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    matrix, score = reconcile()
    for name, data in (("matrix.json", matrix), ("scores.json", score)):
        if args.freeze:
            save(HERE / name, data)
        assert read(HERE / name) == json.loads(json.dumps(data))
    print(json.dumps({k:v for k,v in score.items() if k not in ("missed_ids", "unique_unmatched")},ensure_ascii=False,indent=2))
