"""Verify six reviews and project them onto the frozen comparison. Default to a read-only check."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def digest(content):
    return sha256(content).hexdigest()


def encode(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def reassess():
    plan = read(HERE / "manifest.json")
    parent = ROOT / plan["parent_results"]
    assert digest(parent.read_bytes()) == plan["parent_results_sha256"]
    assert digest((parent.parent / "SHA256SUMS").read_bytes()) == plan["parent_hashes_sha256"]
    snapshot = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert digest(snapshot) == plan["registry_sha256"]
    for case in plan["cases"].values():
        for path, expected in case["sources"].items():
            assert digest((ROOT / path).read_bytes()) == expected, path
    reviews = {}
    for path in sorted((HERE / "reviews").glob("*.json")):
        review = read(path)
        assert review["id"] == path.stem and review["basis"] and review["reason"]
        assert review["evidence"] and any(e.get("path") for e in review["evidence"])
        for evidence in review["evidence"]:
            if evidence.get("path"):
                assert digest((ROOT / evidence["path"]).read_bytes()) == evidence["sha256"], evidence["path"]
            else:
                assert evidence.get("url"), evidence
        reviews[path.stem] = review

    original = read(parent)
    result = dict(experiment=271, registry_version=plan["registry_version"], gt_roots=original["gt_roots"], arms={})
    outputs = {}
    observed = Counter()
    detector_reviews = {}
    summaries = {}
    for key, arm in original["arms"].items():
        path = parent.parent / arm["ledger"]
        assert digest(path.read_bytes()) == arm["ledger_sha256"]
        archive = read(path)
        if not archive["pending"]:
            result["arms"][key] = {**arm, "ledger": f"../{parent.parent.name}/{path.name}"}
            continue
        groups = list(archive["groups"])
        pending, reviewed = [], []
        for old in archive["pending"]:
            ident = old["id"]
            review = reviews[ident]
            observed[ident] += 1
            status = review["disposition"]
            item = dict(id=ident, project=old["project"], claim=old["claim"], members=old["members"],
                        reason=review["reason"], disposition=status, basis=review["basis"],
                        review=f"reviews/{ident}.json")
            summary = summaries.setdefault(ident, dict(project=old["project"], claim=old["claim"],
                                                       status=status, reason=review["reason"], arms=[]))
            summary["arms"].append(key)
            if status == "fp":
                groups.append(item)
            elif status == "pending":
                pending.append(item)
            elif status == "existing_gt":
                # This projection can attach further evidence to an already counted root.
                hits = read(parent.parent / "manifest.json")["root_hits"][key]
                assert review["root"] in hits, "A newly matched registered GT requires a matrix reassessment"
                item["root"] = review["root"]
            else:
                assert status == "extra_confirmed", status
            reviewed.append(item)
            if key == "scanner":
                for member in old["members"]:
                    detector_reviews.setdefault(member["detector"], []).append(
                        dict(entry=member["entry"], status=status, reason=item["reason"]))
        assert len({g["id"] for g in groups}) == len(groups)
        members = [m if isinstance(m, str) else m["alarm"] for g in groups for m in g["members"]]
        assert len(members) == len(set(members))
        if key == "scanner":
            for detector, entries in detector_reviews.items():
                local = [g for g in groups if any(m["detector"] == detector for m in g["members"])]
                result.setdefault("detector_reviews", {})[detector] = dict(fp=len(local), entries=entries)
        outputs[path.name] = encode(dict(parent=str(path.relative_to(ROOT)), parent_sha256=arm["ledger_sha256"],
                                         groups=groups, pending=pending, reviewed=reviewed))
        result["arms"][key] = {**arm, "fp_unique": len(groups), "fp_members": len(members),
                               "pending": len(pending), "precision": [arm["tp"], arm["tp"] + len(groups)],
                               "ledger_sha256": digest(outputs[path.name])}
    assert len(reviews) == 6 and set(reviews) == set(observed)
    assert sum(observed.values()) == 7 and observed["multichain-transfer-permit"] == 2
    result["review_summary"] = list(summaries.values())
    outputs["results.json"] = encode(result)
    return outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Rebuild derived ledgers and scores")
    args = parser.parse_args()
    if not args.write:
        for line in (HERE / "SHA256SUMS").read_text().splitlines():
            checksum, filename = line.split("  ", 1)
            assert digest((HERE / filename).read_bytes()) == checksum, filename
    for relative, content in reassess().items():
        path = HERE / relative
        if args.write:
            path.write_bytes(content)
        else:
            assert content == path.read_bytes(), relative
    print("六项、七条工具记录、四组 Precision 核验通过。")
