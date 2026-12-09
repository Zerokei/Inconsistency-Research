"""Freeze outcome-independent family routing for four validation review groups."""
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
FREEZE = RUN / "protocol/val-final-v1.freeze.json"
GROUPS = ("a", "b", "c", "root")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT))


freeze = json.loads(FREEZE.read_text())
assert freeze["split"] == "validation"
registry = ROOT / freeze["registry_path"]
assert digest(registry) == freeze["registry_sha256"]
families = defaultdict(lambda: {"cases": set(), "projects": set(), "input_ids": set()})
inputs = {}
input_families = defaultdict(set)
for case in freeze["cases"]:
    assert case["split"] == "validation"
    family = case["family"]
    families[family]["cases"].add(case["case_id"])
    families[family]["projects"].add(case["project"])
    for source in case["sources"].values():
        if not source:
            continue
        identifier = source["input_id"]
        families[family]["input_ids"].add(identifier)
        input_families[identifier].add(family)
        body = ROOT / source["source_path"]
        origin = ROOT / source["origin_manifest"]
        assert digest(body) == source["prompt_sha256"]
        assert len(body.read_text()) == source["prompt_chars"]
        assert digest(origin) == source["origin_sha256"]
        row = inputs.setdefault(identifier, {"input_id": identifier, "prompt_chars": source["prompt_chars"],
                                             "prompt_sha256": source["prompt_sha256"], "source_path": source["source_path"],
                                             "origin_manifests": {}, "case_ids": set(), "requests": []})
        assert row["prompt_chars"] == source["prompt_chars"] and row["prompt_sha256"] == source["prompt_sha256"]
        row["origin_manifests"][source["origin_manifest"]] = source["origin_sha256"]
        row["case_ids"].add(case["case_id"])

# There are no cross-family shared inputs in this frozen manifest. Stop if a
# future manifest contradicts the family unit rather than silently split one.
assert not any(len(names) != 1 for names in input_families.values()), "Shared inputs cross frozen families"
request_ids = set()
for request in freeze["final_requests"]:
    assert request["split"] == "validation"
    assert request["request_id"] not in request_ids
    request_ids.add(request["request_id"])
    assert request["input_id"] in inputs
    path = ROOT / request["request_path"]
    assert digest(path) == request["request_sha256"]
    # Neither arm nor target expectation participates in routing or is exposed
    # here; the parent later builds arm-redacted candidate review packages.
    inputs[request["input_id"]]["requests"].append({"request_id": request["request_id"],
                                                     "path": request["request_path"], "sha256": request["request_sha256"]})
assert all(row["requests"] for row in inputs.values()), "A source has no planned final request"
for family, row in families.items():
    row["unique_input_chars"] = sum(inputs[identifier]["prompt_chars"] for identifier in row["input_ids"])
ordered_families = sorted(families, key=lambda name: (-families[name]["unique_input_chars"], name))
loads = {name: 0 for name in GROUPS}
allocations = {name: [] for name in GROUPS}
family_assignments = []
trace = []
for rank, family in enumerate(ordered_families, 1):
    row = families[family]
    group = min(GROUPS, key=lambda name: (loads[name], GROUPS.index(name)))
    before = dict(loads)
    allocations[group].append(family)
    loads[group] += row["unique_input_chars"]
    family_assignments.append({"family": family, "group": group, "rank": rank,
                               "unique_input_chars": row["unique_input_chars"],
                               "unique_input_count": len(row["input_ids"]),
                               "case_ids": sorted(row["cases"]), "projects": sorted(row["projects"]),
                               "input_ids": sorted(row["input_ids"])})
    trace.append({"rank": rank, "family": family, "group": group,
                  "family_unique_input_chars": row["unique_input_chars"],
                  "group_loads_before": before, "group_loads_after": dict(loads)})
group_rows = []
for name in GROUPS:
    identifiers = sorted(identifier for family in allocations[name] for identifier in families[family]["input_ids"])
    assert len(identifiers) == len(set(identifiers))
    ids = set(identifiers)
    group_rows.append({"group": name, "families_in_greedy_order": allocations[name],
                       "family_count": len(allocations[name]), "unique_input_count": len(ids),
                       "unique_input_chars": loads[name], "planned_request_count": sum(len(inputs[i]["requests"]) for i in ids),
                       "case_ids": sorted({case for i in ids for case in inputs[i]["case_ids"]}), "input_ids": identifiers,
                       "request_ids": sorted(request["request_id"] for i in ids for request in inputs[i]["requests"])})
assert sum(len(row["input_ids"]) for row in group_rows) == len(inputs)
assert sum(row["planned_request_count"] for row in group_rows) == len(request_ids)
group_for_family = {row["family"]: row["group"] for row in family_assignments}
serialized_inputs = []
for identifier, row in sorted(inputs.items()):
    family = next(iter(input_families[identifier]))
    serialized_inputs.append({**row, "family": family, "group": group_for_family[family],
                              "case_ids": sorted(row["case_ids"]),
                              "origin_manifests": [{"path": path, "sha256": value} for path, value in sorted(row["origin_manifests"].items())],
                              "requests": sorted(row["requests"], key=lambda request: request["request_id"])})
metadata = {"families": [{"family": name, "case_ids": sorted(families[name]["cases"]),
                           "input_ids": sorted(families[name]["input_ids"]),
                           "unique_input_chars": families[name]["unique_input_chars"]} for name in sorted(families)],
            "inputs": serialized_inputs}
metadata_sha256 = hashlib.sha256(json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
out = {"schema_version": "validation-review-routing.v1", "created_at": datetime.now(timezone.utc).isoformat(),
       "method": "outcome_independent_longest_processing_time_greedy_by_frozen_family",
       "algorithm": {"unit": "entire frozen project family including both arms and all source versions",
                     "weight": "sum of prompt_chars over unique neutral input_ids in that family; count each input once, not once per arm/case",
                     "family_order": "descending unique input character sum, then ascending family string for equal sums",
                     "group_choice": "currently lowest assigned character sum; exact ties use a, b, c, root",
                     "shared_input_policy": "same input_id cannot cross groups; frozen manifest has zero cross-family shared inputs; fail rather than silently split if this changes",
                     "load_changes_after_observing_findings": "prohibited; no result/finding fields are read"},
       "generator": {"path": relative(Path(__file__).resolve()), "sha256": digest(Path(__file__).resolve())},
       "freeze": {"path": relative(FREEZE), "sha256": digest(FREEZE), "frozen_at": freeze["frozen_at"]},
       "registry": {"path": relative(registry), "sha256": digest(registry)},
       "routing_metadata_sha256": metadata_sha256,
       "outcome_fields_used": [], "detector_outputs_read": False, "model_calls": False,
       "identity_checks": ["freeze registry hash", "every neutral source SHA256 and Unicode character count", "every explicit origin manifest SHA256", "every planned request JSON SHA256", "unique request IDs", "no cross-family shared input", "all inputs/requests assigned exactly once"],
       "summary": {"families": len(families), "case_count": len(freeze["cases"]), "unique_inputs": len(inputs),
                   "planned_requests": len(request_ids), "total_unique_input_chars": sum(loads.values()),
                   "cross_family_shared_input_count": 0, "maximum_group_chars": max(loads.values()),
                   "minimum_group_chars": min(loads.values()), "max_minus_min_chars": max(loads.values()) - min(loads.values())},
       "groups": group_rows, "family_assignments": family_assignments, "assignment_trace": trace,
       "routing_metadata": metadata}
destination = RUN / "evaluation/validation-review-routing.v1.json"
with destination.open("x") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
summary = ["验证集四组评审路由已按冻结源码体量分配，未读取任何验证输出。相同项目族、共享输入、两组检测和各源码版本始终在同一评审组。", "",
           "算法：每族只计一次 unique input 的字符数；按总量降序，同量按 family 名排序；逐族分配给当前最轻组，组负载相同按 a、b、c、root 固定顺序。", "",
           "| 评审组 | 项目族 | 唯一输入 | 计划请求 | 唯一输入字符总量 |", "|---|---:|---:|---:|---:|"]
for row in group_rows:
    summary.append(f"| {row['group']} | {row['family_count']} | {row['unique_input_count']} | {row['planned_request_count']} | {row['unique_input_chars']:,} |")
summary.extend(["", f"合计 {len(families)} 族、{len(inputs)} 唯一输入、{len(request_ids)} 请求；最大组与最小组相差 {out['summary']['max_minus_min_chars']:,} 字符。", ""])
for row in group_rows:
    summary.extend([f"{row['group']}：" + "、".join(row["families_in_greedy_order"]), ""])
summary.extend([f"冻结清单 SHA256：`{digest(FREEZE)}`。", "", f"路由元数据 SHA256：`{metadata_sha256}`。", "",
                "所有源码正文、origin 和请求 JSON 的哈希已核验。路由不会因候选数或检测结果重新平衡；字符负载不等同实际评审时长。", ""])
summary_path = RUN / "evaluation/validation-review-routing.v1.summary.md"
with summary_path.open("x") as handle:
    handle.write("\n".join(summary))
print(json.dumps({"routing": relative(destination), "sha256": digest(destination),
                  "summary": out["summary"], "groups": group_rows}, ensure_ascii=False))
