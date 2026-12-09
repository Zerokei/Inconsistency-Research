"""Build and verify the paper cohort and its root-level evaluation without inference."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COHORT = ROOT / "datasets/cohorts/overgrant-r257.json"
BEAN = HERE.parent / "277-bean-tool-comparison"
BASE = HERE.parent / "272-e2-gt-rescore"
SCOPE = HERE.parent / "276-overgrant-cohort-audit"
TOOLS = {"scanner": "Scanner", "actaint": "ACTaint", "trace-4o": "TRACE · GPT-4o",
         "trace-luna-json": "TRACE · Luna 裸 JSON 兼容", "trace-luna": "TRACE · Luna 原版"}
REASONS = {"评测所需材料不足": "insufficient_evidence", "不符合本文的越权研究范围": "outside_scope"}


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def exclusions():
    registered, historical = {}, {}
    table = None
    reason = None
    for line in (SCOPE / "screening.md").read_text().splitlines():
        if line.startswith("## "):
            table = historical if "历史排除" in line else registered
        if line.startswith("### "):
            reason = REASONS.get(line[4:].split("（")[0])
        if not line.startswith("| ") or not reason or "](../../datasets/" not in line:
            continue
        item, detail, _, evidence = line.strip("| ").split(" | ", 3)
        if table is historical:
            key = re.search(r"excluded_cases/([^/]+)/", item)[1]
        else:
            case, finding = re.search(r"\[([^\[\]]+) / ([^\[\]]+)\]", item).groups()
            key = f"{case}/{finding}"
        assert key not in table
        table[key] = dict(reason=reason, detail=detail, rationale=evidence.split(" [复核]")[0].rstrip())
    return registered, historical


def build_cohort(plan, registry, old, bean, family):
    registered, excluded_cases = exclusions()
    identities = defaultdict(list)
    for review in read(BASE / "actaint.json")["reviews"]:
        identities[review["root"]].append(review["case"] + "/" + review["finding"])
    key = family["root"]
    assert key == bean["case"] + "/" + bean["finding"] and key not in old and family["family_result"] == "TP"
    identities[key] = [key]
    assert identities.keys() == old.keys() | {key}
    catalog = {c["case_id"]: c for c in registry["cases"] if c["status"] == "classified"}
    assert set(excluded_cases) == {c["case_id"] for c in registry["cases"] if c["status"] == "excluded"}
    inventory = set()
    for case, meta in catalog.items():
        raw = (ROOT / meta["case_json"]).read_bytes()
        assert sha256(raw).hexdigest() == meta["case_json_sha256"], case
        inventory.update(case + "/" + f["id"] for f in json.loads(raw)["evaluation_reference"]["judge"])
    assert Counter(f for aliases in identities.values() for f in aliases) == Counter(inventory)
    included, excluded = {}, {}
    for root, aliases in identities.items():
        entry = dict(project=catalog[aliases[0].rsplit("/", 1)[0]]["project"], findings=aliases)
        direction = old[root]["decision"] if root != key else "过授"
        if direction in ("过授", "双向"):
            included[root] = dict(**entry, original_direction=direction)
        else:
            matching, = (f for f in aliases if f in registered)
            excluded[root] = dict(**entry, **registered.pop(matching))
    assert not registered and len(included) == 157
    in_cases = {f.rsplit("/", 1)[0] for entry in included.values() for f in entry["findings"]}
    out_cases = {f.rsplit("/", 1)[0] for entry in excluded.values() for f in entry["findings"]}
    assert in_cases | out_cases == catalog.keys()
    counts = dict(included_roots=len(included), included_findings=sum(len(e["findings"]) for e in included.values()),
                  included_cases=len(in_cases), mixed_cases=len(in_cases & out_cases),
                  excluded_roots=len(excluded), registered_cases_entirely_outside=len(out_cases - in_cases),
                  historically_excluded_cases=len(excluded_cases))
    return dict(registry_version=registry["registry_version"], registry_sha256=plan["registry_sha256"],
                definition=plan["definition"], counts=counts, included=included, excluded_roots=excluded,
                historical_exclusions=excluded_cases)


def bean_fp_review(case):
    job = "ccfec864877aedddc692eccb"
    generated = read(BEAN / "luna-json/generated" / (job + ".json.gz"))
    alarm = read(BEAN / "luna-json/static" / (job + ".json.gz"))
    assert alarm["key"] == generated["key"] == job and generated["name"] == "claim"
    assert alarm["result"] == "State variable modification without permission control."
    assert "signatureClaimed[_signature] = true;" in generated["code"] and "_transfer" not in generated["code"]
    bean_reports = [r["taint_report"] for r in read(BEAN / "actaint/detect/output/result.json")["contracts"] if r.get("taint_report")]
    assert len(bean_reports) == 1 and bean_reports[0].count("Function:") == 1 and "replayed" in bean_reports[0]
    return dict(id=f"fp/{case}/{job}", case=case, arm="trace-luna-json",
                reason="报警声称任何调用者均可写入领取标记。补全函数省去了原入口的验签和支付，只保留标记赋值。该主张与原实现不符，且没有报告签名权益已消费仍能再次付款。")


def ratio(n, d):
    return [n, d] if d else None


def fp_in_cohort(tool, group, projects, kept):
    members = group["members"]
    if tool == "scanner":
        if "cases" in group:
            cases = set(group["cases"])
        else:
            # Some historical groups name only a project. Its cases all have the
            # same inclusion decision here, even where several share its code.
            name = {"Vader 2021-04": "Vader"}.get(group["project"], group["project"])
            cases = {case for case, project in projects.items() if project.startswith(name)}
            assert cases and (cases <= kept or cases.isdisjoint(kept)), group["id"]
    else:
        delimiter = "#" if tool == "actaint" else "/"
        cases = {member.split(delimiter, 1)[0] for member in members}
    assert cases and cases <= projects.keys(), group["id"]
    return bool(cases & kept)


def evaluate(cohort, old, bean, family, registry):
    targets = set(cohort["included"])
    prior = read(BASE / "results.json")
    arms = {item["tool"]: item for item in bean["arms"]}
    frozen = read(HERE / "detector-evidence.json")
    all_roots = targets | set(cohort["excluded_roots"])
    projects = {c["case_id"]: c["project"] for c in registry["cases"] if c["status"] == "classified"}
    kept_cases = {f.rsplit("/", 1)[0] for row in cohort["included"].values() for f in row["findings"]}
    scores = {}
    hits_by_root = defaultdict(list)
    bean_review = bean_fp_review(bean["case"])
    for tool, title in TOOLS.items():
        detected = {key for key, item in old.items() if tool in item["hit_by"]}
        if arms[title]["root_hit"]:
            detected.add(family["root"])
        old_fp = set()
        removed_fp = set()
        if tool in prior["arms"]:
            arm = prior["arms"][tool]
            ledger = BASE / arm["ledger"]
            assert sha256(ledger.read_bytes()).hexdigest() == arm["ledger_sha256"]
            groups = read(ledger)["groups"]
            old_fp = {group["id"] for group in groups}
            assert len(old_fp) == arm["fp_unique"] and arm["pending"] == 0
            removed_fp = {g["id"] for g in groups if not fp_in_cohort(tool, g, projects, kept_cases)}
        if tool == bean_review["arm"]:
            assert arms[title]["entry_alarm"] and not arms[title]["root_hit"] and bean_review["id"] not in old_fp
            old_fp.add(bean_review["id"])
        for root in detected:
            hits_by_root[root].append(tool)
        retained = detected & targets
        tp, fp = len(retained), len(old_fp - removed_fp)
        scores[tool] = dict(title=title, tp=tp, fp=fp, fn=len(targets)-tp, recall=ratio(tp, len(targets)),
                            precision=ratio(tp, tp+fp), removed_hit_ids=sorted(detected-targets),
                            removed_fp_ids=sorted(removed_fp), fp_all_inputs=len(old_fp),
                            precision_all_inputs=ratio(tp, tp+len(old_fp)),
                            precision_all_reports=ratio(tp, len(detected)+len(old_fp)))
    detectors = {}
    detected_by = defaultdict(dict)
    assigned = defaultdict(list)
    for key, detector in frozen.items():
        raw_targets, hits = set(detector["targets"]), detector["hits"]
        assert raw_targets <= all_roots and hits.keys() <= all_roots
        family_targets = raw_targets & targets
        for root in raw_targets:
            assigned[root].append(key)
        for root, status in hits.items():
            detected_by[root][key] = status
        confirmed = {r for r in targets if hits.get(r) == "target"}
        assert confirmed <= family_targets
        discoveries = {r for r in targets if hits.get(r) == "discovery"}
        assert not discoveries & family_targets
        tp, fp = len(confirmed | discoveries), detector["fp"]
        detectors[key] = dict(title=detector["title"], version=detector["version"], targets=len(family_targets),
                              target_tp=len(confirmed), discovery_tp=len(discoveries), tp=tp, fp=fp,
                              fn=len(family_targets-confirmed), other_tp=sum(hits.get(r)=="other" for r in targets),
                              external_other=detector["external_other"], removed_hits=sorted(hits.keys()-targets),
                              precision=ratio(tp, tp+fp), recall=ratio(len(confirmed),len(family_targets)))
    assert not scores["scanner"]["removed_fp_ids"]  # all 29 groups have retained input
    assert set(detected_by) == {r for r in all_roots if "scanner" in hits_by_root[r]}
    assert detectors["debit"]["target_tp"] == family["tp"] == len(family["target_findings"])
    rows = {r:dict(hit_by=hits_by_root[r], detector_targets=assigned[r], detector_hits=detected_by.get(r, {})) for r in cohort["included"]}
    return dict(registry_version=cohort["registry_version"], cohort="datasets/cohorts/overgrant-r257.json",
                count=len(targets), tools=scores, detectors=detectors, roots=rows, bean_fp_review=bean_review)


def main(write, sources):
    plan = read(HERE / "manifest.json")
    for path, digest in plan["inputs"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    snapshot = gzip.decompress((BEAN / "registry.json.gz").read_bytes())
    assert sha256(snapshot).hexdigest() == plan["registry_sha256"]
    registry = json.loads(snapshot)
    assert registry["registry_version"] == plan["registry_version"]
    old = read(HERE.parent / "274-authorization-scope-rescore/results.json")["roots"]
    bean = read(BEAN / "results.json")
    family = read(HERE.parent / "278-e1-bean-target-set/results.json")
    cohort = build_cohort(plan, registry, old, bean, family)
    results = evaluate(cohort, old, bean, family, registry)
    for path, obj in [(COHORT, cohort), (HERE / "results.json", results)]:
        text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
        if write:
            path.write_text(text)
        else:
            assert path.read_text() == text, path
    if sources:
        kept = {f.rsplit("/", 1)[0] for row in cohort["included"].values() for f in row["findings"]}
        inputs = {case["case_id"]: case["source_files"] for case in registry["cases"] if case["case_id"] in kept}
        assert set(inputs) == kept
        print(json.dumps(inputs, ensure_ascii=False, indent=2))
        return
    print(cohort["counts"])
    for arm in results["tools"].values():
        print(arm["title"], arm["tp"], arm["fp"], arm["fn"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--sources", action="store_true", help="输出论文样本对应的源码登记，不附 GT 或命中标签")
    args = parser.parse_args()
    main(args.write, args.sources)
