"""Build the local detector matrix from selected frozen evaluations."""
from collections import Counter
import csv
import gzip
from hashlib import sha256
import json
import shutil
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def frozen_case_metadata(root, case):
    path = root / case["metadata_path"]
    if not path.is_file():
        # A case can move to the archive after this evaluation was frozen.
        registry = read(root / "datasets/manifest.json")
        registered, = (row for row in registry["cases"] if row["case_id"] == case["case_id"])
        path = root / registered["metadata_path"]
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != case["metadata_sha256"]:
        # A finding revision keeps the previous case metadata with its transaction.
        revisions = read(root / "datasets/manifest.json").get("reference_revision_runs", [])
        for event in reversed(revisions):
            if event["case_id"] == case["case_id"]:
                saved = root / event["run"] / "before" / case["metadata_path"]
                if saved.is_file():
                    previous = saved.read_bytes()
                    if sha256(previous).hexdigest() == case["metadata_sha256"]:
                        return json.loads(previous)
        raise ValueError(f'{case["case_id"]} 的元数据与冻结评测指纹不符')
    return json.loads(raw)


# Labels in the cross-family adjudication ledger. New labels require review.
LABELS = {
    "113 registry 235 TP": ("init", "target"),
    "113 初始化主身份及已登记别名": ("init", "target"),
    "113 初始化家族 TP": ("init", "target"),
    "113 已登记的 Other_TP": ("init", "other"),
    "86 debit 严格命中": ("debit", "target"),
    "86 substep 严格命中": ("substep", "target"),
    "86 role 严格命中": ("role", "target"),
    "89 代扣指令严格命中": ("order", "target"),
    "89 冻结报警经 GT 补录台账核实": ("order", "other"),
    "108 目标根因命中": ("forward", "target"),
    "108 已确认的同入口另一根因": ("forward", "other"),
    "108 入口裁决核实的额外 finding": ("forward", "other"),
    "97 v28 家族内逐 finding 核实": ("identity", "target"),
    "97 v28 已登记家族外命中": ("identity", "other"),
}


def apply_entry_review(exp, registry, column, by_finding, original, review):
    inventory = read(exp / "86-full-detector-e2e/inventory.json")
    key = column["key"]
    alarms = {k: v["status"] for k, v in original.items() if inventory[k]["family"] == key}
    decisions = review["reviews"]
    if (review["registry_version"] > registry or review["family"] != key or
            set(decisions) != {k for k, status in alarms.items() if status != "target"}):
        raise ValueError(f"{key} 复核版本或报警集合与冻结评测不一致")
    counts = Counter(target=sum(status == "target" for status in alarms.values()), Other_TP=0, FP=0, pending=0)
    unmatched = []
    for task, decision in decisions.items():
        status = decision["status"]
        entry = inventory[task]
        label = f'{entry["project"]} · {entry["name"]} L{entry["line"]}'
        reason = decision["reason"]
        counts[status] += 1
        if status == "Other_TP":
            row = by_finding[decision["gt"]]
            if row["id"] in column["targets"]:
                raise ValueError(f'{key} 非目标裁决意外匹配目标 {task}')
            hit = row["hits"].setdefault(key, ["other", ""])
            hit[1] = (hit[1] + f'\n{label} · {reason} · {task}').strip()
        elif status in ("FP", "pending"):
            unmatched.append(dict(entry=label, status=status, reason=reason))
        else:
            raise ValueError(f"{key} 未识别的裁决 {status}")
    # The sole adjudicated FP in this revision has one entry and one root cause.
    column.update(fp=counts["FP"], alarm_counts=dict(counts), unmatched=unmatched)


def apply_substep_review(exp, column, rows):
    report = exp / column["report"]
    score = read(report)
    decisions = read(report.with_name("adjudications.json"))
    protocol = read(report.with_name("evaluation-protocol.json"))
    inventory = read(exp / "208-public-substep-scan/r247/inventory.json")
    by_id = {row["id"]: row for row in rows}
    references = {**protocol["targets"], **protocol["other_gt"]}
    counts = Counter()
    findings = {}
    unmatched = []
    for task, decision in decisions.items():
        status, finding = decision["status"], decision["finding"]
        item = inventory[task]
        entry = f'{item["project"]} · {item["contract"]}.{item["name"]} L{item["line"]}'
        reason = decision["basis"]
        counts[status] += 1
        if findings.setdefault(finding, status) != status:
            raise ValueError(f"② 同一根因裁决不一致 {finding}")
        if status in ("TP", "Other_TP"):
            if references.get(task) != finding or (task in protocol["targets"]) != (status == "TP"):
                raise ValueError(f"② 裁决与冻结目标不一致 {task}")
            hit = by_id[finding]["hits"].setdefault("substep", ["target" if status == "TP" else "other", ""])
            hit[1] = (hit[1] + f"\n{entry} · {reason} · {task}").strip()
        elif status == "FP":
            unmatched.append(dict(entry=entry, status=status, reason=reason))
        else:
            raise ValueError(f"② 未识别的裁决 {status}")
    targets = set(protocol["targets"].values())
    hits = {finding for finding, status in findings.items() if status == "TP"}
    if (not score["final"] or len(decisions) != score["alerts"]
            or Counter(findings.values()) != score["unique_findings"]
            or hits != set(score["confirmed_gt"]) or targets - hits != set(score["remaining_targets"])):
        raise ValueError("② 逐项裁决与冻结评分不一致")
    column.update(targets=targets, fp=score["unique_findings"]["FP"],
                  unmatched=unmatched, alarm_counts=dict(target=counts["TP"], Other_TP=counts["Other_TP"],
                                                        FP=counts["FP"], pending=0))


def apply_economic_review(exp, columns, by_finding, registry):
    folder = exp / "238-economic-taint-budget-replay"
    release = read(folder / "v1/release.json")
    release_report = (folder / "v1/RELEASE.md").relative_to(exp).as_posix()
    selected = {key for key, column in columns.items() if column["report"] == release_report}
    credit = columns["entitlement-credit"]
    credit_v2 = credit["report"] == "248-economic-credit-corpus/results.json"
    order = columns["order"]
    order_v2 = order["report"] == "251-order-corpus/results.json"
    v1_keys = {f["column"] for f in release["families"].values()}
    v2_keys = {col["key"] for col, active in ((credit, credit_v2), (order, order_v2)) if active}
    if release["registry_version"] != registry or selected != v1_keys - v2_keys:
        raise ValueError("经济操作发布清单与选版不一致")
    for path, expected in {**release["components"], **release["evaluation"]}.items():
        if sha256((exp / path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"经济操作 V1 冻结文件变化 {path}")
    baseline = exp / read(folder / "manifest.json")["parent"]
    primary = read(baseline / "results.json")["primary"]
    notes = read(baseline / "adjudications.json")
    replay = read(folder / "results.json")
    patched = replay["judgments"]
    if set(patched) != {r["task"] for r in primary if r["state"] == "incomplete"}:
        raise ValueError("经济操作补测入口不匹配")
    all_alarms = Counter()
    for family, spec in release["families"].items():
        key = spec["column"]
        if key not in selected:
            continue
        column = columns[key]
        targets = set(spec["target_findings"])
        for gt, findings in spec["target_findings"].items():
            if not findings or {by_finding[f]["id"] for f in findings} != {gt}:
                raise ValueError(f"经济操作目标映射错误 {family} #{gt}")
        counts = Counter(target=0, Other_TP=0, FP=0, pending=0)
        exceptions = []
        target_entries = {}
        for row in primary:
            if row["family"] != family:
                continue
            task, gt = row["task"], str(row["gt"])
            if row["kind"] == "gt":
                target_entries.setdefault(gt, []).append(task)
            label = patched[task]["classification"] if task in patched else row["classification"]
            if not label:
                continue
            note = patched[task] if task in patched else notes[task]
            verdict = note["verdict"] if task in patched else row["verdict"]
            if note["classification"] != label or verdict != "confirmed":
                raise ValueError(f"经济操作报警与裁决不匹配 {task}")
            reason = note["rationale"] if task in patched else note["reason"]
            all_alarms[label] += 1
            if label == "TP":
                findings = spec["target_findings"][gt]
                hit_row = by_finding[findings[0]]
                if (note["gt"] != row["gt"] or row["kind"] != "gt" or
                        Path(row["source"]).parts[2] not in {i["case"] for i in hit_row["items"]}):
                    raise ValueError(f"经济操作目标入口身份不匹配 {task}")
                counts["target"] += 1
                hit = hit_row["hits"].setdefault(key, ["target", ""])
                evidence = f'{row["name"]} · 实验 {"238" if task in patched else "234"} · {reason} · {task}'
                hit[1] = (hit[1] + "\n" + evidence).strip()
            elif label in ("FP", "pending"):
                counts[label] += 1
                exceptions.append(dict(entry=row["name"], status=label, reason=reason))
            else:
                raise ValueError(f"经济操作未登记报警类型 {label}")
        score = replay["projection"][family]
        hits = {str(n) for n in score["hits"]}
        if (set(target_entries) != targets or len(targets) != score["targets"] or hits != targets or
                counts["target"] != sum(map(len, target_entries.values()))):
            raise ValueError(f"经济操作 V1 根因与目标入口未全部对齐 {family}")
        column.update(targets=targets, fp=counts["FP"], alarm_counts=dict(counts), unmatched=exceptions,
                      cohort="开发队列")
    if selected == v1_keys and all_alarms != replay["projected_primary_alarm_entries"]:
        raise ValueError("经济操作 V1 报警计数与冻结结果不一致")
    if credit_v2:
        apply_credit_v2(exp, credit, by_finding, registry)
    if order_v2:
        apply_order_v2(exp, order, by_finding, registry)


def economic_v2_release(exp, column, registry):
    folder = (exp / column["report"]).parent
    release = read(folder / "v2/release.json")
    if (release["registry_version"], release["column"], release["version"]) != (registry, column["key"], "V2"):
        raise ValueError(f'{column["key"]} V2 的发布身份与选版不符')
    for name, pin in (("results", "score"), ("adjudications", "adjudications"), ("manifest", "manifest")):
        if sha256((folder / (name + ".json")).read_bytes()).hexdigest() != release[pin + "_sha256"]:
            raise ValueError(f'{column["key"]} V2 冻结记录变化 {name}')
    return release, read(folder / "results.json")


def apply_order_v2(exp, column, by_finding, registry):
    release, score = economic_v2_release(exp, column, registry)
    targets = release["family_targets"]
    for gt, findings in targets.items():
        if {by_finding[f]["id"] for f in findings} != {gt}:
            raise ValueError(f"E2 目标身份不符 {gt}")
    confirmed = {key: r for key, r in score["reviews"].items() if r["verdict"] == "confirmed"}
    if set(confirmed) != set(release["alarms"]) or len(confirmed) != score["verdicts"]["confirmed"]:
        raise ValueError("E2 定版报警与终审结果不一致")
    counts = Counter(target=0, Other_TP=0, FP=0, pending=0)
    roots = {"TP": set(), "FP": set(), "pending": set()}
    exceptions = []
    for request, review in confirmed.items():
        alarm = release["alarms"][request]
        label, gt = review["classification"], review["root"]
        if (label not in roots or (alarm["classification"], alarm["root"], alarm["receipt_sha256"])
                != (label, gt, review["receipt_sha256"])):
            raise ValueError(f"E2 终审回执与根因裁决不符 {request}")
        roots[label].add(gt)
        entry = f'{review["host"]}.{review["entry"]}'
        if label == "TP":
            counts["target"] += 1
            row = by_finding[targets[gt][0]]
            hit = row["hits"].setdefault(column["key"], ["target", ""])
            evidence = f'{entry} · 实验 {alarm["experiment"]} · {alarm["reason"]} · {request}'
            hit[1] = (hit[1] + "\n" + evidence).strip()
        else:
            counts[label] += 1
            exceptions.append(dict(entry=entry, status=label, reason=alarm["reason"]))
    tp, fp = len(roots["TP"]), len(roots["FP"])
    if (any(values != set(score[key]) for key, values in roots.items()) or score["Other_TP"]
            or set(targets) - roots["TP"] != set(score["FN"])
            or score["adjudicated_precision"] != [tp, tp + fp] or score["target_recall"] != [tp, len(targets)]):
        raise ValueError("E2 矩阵与冻结的根因计分不一致")
    column.update(targets=set(targets), fp=fp, alarm_counts=dict(counts), unmatched=exceptions,
                  cohort="预设八个目标 GT", precision_scope="已裁决")


def apply_credit_v2(exp, column, by_finding, registry):
    folder = (exp / column["report"]).parent
    release, score = economic_v2_release(exp, column, registry)
    notes = read(folder / "adjudications.json")
    targets = release["family_targets"]
    counts = Counter(target=0, Other_TP=0, FP=0, pending=0)
    hits, fp_groups, reviewed_errors = set(), set(), set()
    exceptions = []
    for review in score["reviews"]:
        if review["verdict"] != "confirmed":
            continue
        request = review["request"]
        entry = f'{review["host"]}.{review["entry"]}'
        if review["classification"] == "TP":
            gt = str(review["root"])
            target = targets[gt]
            if request != target["request"] or {by_finding[f]["id"] for f in target["findings"]} != {gt}:
                raise ValueError(f"E3 确认回执与登记根因不符 {request}")
            row = by_finding[target["findings"][0]]
            row["hits"][column["key"]] = ["target", f'{entry} · 实验 {target["experiment"]} · {target["reason"]} · {request}']
            counts["target"] += 1
            hits.add(gt)
        elif review["classification"] == "FP":
            note = notes[request]
            if (note["fp_group"], note["receipt_sha256"]) != (review["fp_group"], review["receipt_sha256"]):
                raise ValueError(f"E3 误报根因与回执不符 {request}")
            exceptions.append(dict(entry=entry, status="FP", reason=note["reason"]))
            counts["FP"] += 1
            fp_groups.add(note["fp_group"])
            reviewed_errors.add(request)
        else:
            raise ValueError(f"E3 未登记的报警裁决 {request}")
    if (hits != set(targets) or hits != set(map(str, score["covered"])) or reviewed_errors != set(notes)
            or fp_groups != set(score["fp_groups"]) or sum(counts.values()) != score["verdicts"]["confirmed"]
            or score["audited_family_precision"] != [len(hits), len(hits) + len(fp_groups)]
            or score["prespecified_recall"] != [len(hits), len(targets)]):
        raise ValueError("E3 矩阵与冻结的根因计分不一致")
    column.update(targets=set(targets), fp=len(fp_groups), alarm_counts=dict(counts), unmatched=exceptions,
                  cohort="预设九个目标 GT", precision_scope="已审")


def apply_business_config_review(exp, column, by_finding):
    report = exp / column["report"]
    score = read(report)["results"]["narrow"]
    decisions = read(report.with_name("adjudications.json"))
    scope = {item["root"] for item in read(exp / "195-business-callee-gt-scope/scope.json")
             if item["scope"] == "in"}
    baseline = {row["id"]: row["items"] for row in read(exp / "183-business-config-corpus/baseline.json")}
    key = column["key"]
    registered = {d["root"] for d in decisions.values() if d["narrow"] in ("TP", "Other_TP")}
    mapped = {}
    for root_id in scope | registered:
        rows = [by_finding[item["case"] + "/" + item["finding"]] for item in baseline[root_id]]
        if len({row["id"] for row in rows}) != 1:
            raise ValueError(f"⑥-B 冻结根因 {root_id} 的 finding 映射到多个当前根因")
        mapped[root_id] = rows[0]
    if len({r["id"] for r in mapped.values()}) != len(mapped):
        raise ValueError("⑥-B 冻结根因在当前矩阵中发生合并，需重新复核")
    column["targets"] = {mapped[root_id]["id"] for root_id in scope}
    roots = {label: set() for label in ("TP", "Other_TP", "FP", "external", "pending")}
    counts = Counter()
    unmatched = []
    for task, decision in decisions.items():
        label, root_id = decision["narrow"], decision["root"]
        roots[label].add(root_id)
        counts[label] += 1
        entry = f'{decision["entry"]} L{decision["entry_line"]}'
        reason = decision["reason"]
        if label in ("TP", "Other_TP"):
            if (root_id in scope) != (label == "TP"):
                raise ValueError(f"⑥-B 裁决与冻结目标不一致 {task}")
            hit = mapped[root_id]["hits"].setdefault(key, ["target" if label == "TP" else "other", ""])
            hit[1] = (hit[1] + f"\n{entry} · {reason} · {task}").strip()
        else:
            unmatched.append(dict(entry=entry, status=label, reason=reason))
    if (counts != score["entry_labels"] or roots["TP"] != set(score["hits"])
            or scope - roots["TP"] != set(score["misses"]) or roots["FP"] != set(score["fp_roots"])
            or any(len(group) != score[label] for label, group in roots.items())):
        raise ValueError("⑥-B 逐入口裁决与冻结评分不一致")
    column.update(fp=len(roots["FP"]), unmatched=unmatched, alarm_counts=dict(
        target=counts["TP"], Other_TP=counts["Other_TP"], FP=counts["FP"],
        external=counts["external"], pending=counts["pending"]))


def apply_pair_review(exp, column, by_finding):
    report = exp / column["report"]
    score = read(report)
    family = score["family"]
    reviews = read(report.with_name("reviews.json"))
    targets = set(family["target_ids"])
    expected_ids = targets | {r["matched_root"] for r in reviews if r["matched_root"]}
    mapped = {}
    for item in read(exp / "229-pair-gt-census/cohort.json"):
        root_id = item["id"]
        if root_id in expected_ids:
            aliases = [by_finding[f'{f["case"]}/{f["finding"]}'] for f in item["items"]]
            if not aliases or any(row["id"] != root_id for row in aliases):
                raise ValueError(f"权限参照函数对根因身份不一致 {root_id}")
            mapped[root_id] = aliases[0]
    if mapped.keys() != expected_ids:
        raise ValueError("权限参照函数对裁决存在未映射的根因")

    counts = Counter(target=0, Other_TP=0, FP=0, pending=0)
    hits, other, fp = set(), set(), set()
    unmatched = []
    for item in reviews:
        if item["status"] != "completed":
            raise ValueError(f'权限参照函数对存在无效回执 {item["origin"]}')
        if item["verdict"] != "report":
            continue
        root_id = item["matched_root"]
        label = f'{item["contract"]}.{item["a"]} · 参照 {item["b"]} · {item["origin"]}'
        reason = item["basis"]
        if root_id is None:
            counts["FP"] += 1
            fp.add(item["unmatched_claim"])
            unmatched.append(dict(entry=label, status="FP", reason=reason))
            continue
        if root_id in targets:
            counts["target"] += 1
            hits.add(root_id)
            status = "target"
        else:
            counts["Other_TP"] += 1
            other.add(root_id)
            status = "other"
        hit = mapped[root_id]["hits"].setdefault(column["key"], [status, ""])
        hit[1] = (hit[1] + f"\n{label} · {reason}").strip()
    if (len({r["request_sha256"] for r in reviews}) != len(reviews) or len(reviews) != score["returned"]
            or hits != set(family["hits"]) or targets - hits != set(family["fn_ids"])
            or (len(hits), len(fp), len(other), len(targets - hits), counts["pending"])
            != tuple(family[k] for k in ("TP", "FP", "Other_TP", "FN", "pending"))
            or counts["target"] != score["alarm"]["tp"] or counts["FP"] != score["alarm"]["fp"]
            or sum(counts.values()) != score["reports"] or None in fp):
        raise ValueError("权限参照函数对逐项裁决与冻结评分不一致")
    column.update(targets=targets, fp=len(fp), alarm_counts=dict(counts), unmatched=unmatched)


def apply_cross_review(exp, column, by_finding):
    report = exp / column["report"]
    result = read(report)
    roots = result["roots"]["new"]
    targets = set(read(report.with_name("manifest.json"))["targets"])
    if targets != set(roots["TP"] + roots["FN"]):
        raise ValueError("跨合约目标与实验 256 裁决不一致")
    column["targets"] = {by_finding[f]["id"] for f in targets}
    reasons = {}
    with report.with_name("judgments.tsv").open(encoding="utf-8") as stream:
        for item in csv.DictReader(stream, delimiter="\t"):
            if item["arm"] == "new" and item["class"] in ("TP", "Other_TP"):
                reasons.setdefault(item["root"], []).append(item["basis"] + " · " + item["task_suffix"])
    registered_other = set(roots["Other_TP"]) & by_finding.keys()
    if set(roots["Other_TP"]) - registered_other != {"2021-04-vader/H-12"}:
        raise ValueError("跨合约库外 Other_TP 发生变化，请复核身份映射")
    for status, findings in (("target", roots["TP"]), ("other", registered_other)):
        for finding in findings:
            by_finding[finding]["hits"][column["key"]] = [status, "\n".join(reasons[finding])]
    column["fp"] = len(roots["FP"])
    column["external_other"] = len(roots["Other_TP"]) - len(registered_other)
    return result["metrics"]["new"]


def matches_frozen_cases(current, frozen):
    """Allow newly registered state evidence while keeping the evaluation cohort frozen."""
    if len(current) != len(frozen):
        return False
    for row, original in zip(current, frozen):
        if row == original:
            continue
        previous_paths = {asset["path"] for asset in original["assets"]}
        prefix = original["directory"] + "/description/assets/"
        retained = []
        for asset in row["assets"]:
            path = asset["path"]
            if path in previous_paths:
                retained.append(asset)
            elif not (path in (prefix + "instance-bindings.json", prefix + "instance-binding-imports.json")
                      or path.startswith((prefix + "deployment/", prefix + "storage-snapshots/"))):
                return False
        if {**row, "assets": retained} != original:
            return False
    return True


def apply_actaint(exp, selection, rows):
    raw = (exp / selection["evaluation"]).read_bytes()
    if sha256(raw).hexdigest() != selection["sha256"]:
        raise ValueError("ACTaint 冻结裁决哈希不符")
    score = json.loads(raw)
    decisions = {(r["case"], r["finding"]): r for r in score["reviews"]}
    if len(decisions) != len(score["reviews"]) or len(decisions) != score["finding_count"]:
        raise ValueError("ACTaint 裁决有重复或计数不符")
    for row in rows:
        evidence = []
        for item in row["items"]:
            key = (item["case"], item["finding"])
            r = decisions.pop(key)
            if (r["root"] != row["id"] or sha256(item["description"].encode()).hexdigest() != r["description_sha256"]
                    or r["status"] not in {"hit", "miss"} or (r["status"] == "hit" and not r["blocks"])):
                raise ValueError(f"ACTaint 裁决与矩阵根因不符 {key}")
            evidence.append({k: r[k] for k in ("case", "finding", "blocks", "reason", "status")})
        row["actaint"] = dict(hit=any(r["status"] == "hit" for r in evidence), evidence=evidence)
    if decisions or len(rows) != score["root_count"] or sum(r["actaint"]["hit"] for r in rows) != score["root_hits"]:
        raise ValueError("ACTaint 根因清单或命中数不符")
    return dict(registry=score["registry_version"], cases=score["case_count"], findings=score["finding_count"],
                tp=score["root_hits"], fn=len(rows) - score["root_hits"])


def apply_trace(exp, selection, rows):
    raw = (exp / selection["evaluation"]).read_bytes()
    key = selection["key"]
    if sha256(raw).hexdigest() != selection["sha256"]:
        raise ValueError(f"{key} 冻结结果哈希不符")
    score = json.loads(raw)
    roots = {r["root"]: r["hit"] for r in score["roots"]}
    findings = {(c["case"], f["id"]): f for c in score["cases"] for f in c["findings"]}
    for row in rows:
        evidence = []
        for item in row["items"]:
            identity = (item["case"], item["finding"])
            finding = findings.pop(identity)
            if finding["root"] != row["id"] or finding["coverage"] not in ("complete", "partial"):
                raise ValueError(f"{key} 案例身份或运行状态不符 {identity}")
            evidence.append(dict(case=item["case"], finding=item["finding"], hit=finding["root_hit"],
                                 entry=finding["entry_hit"], matches=len(finding["evidence"]),
                                 coverage=finding["coverage"]))
        hit = roots.pop(row["id"])
        if hit != any(e["hit"] for e in evidence):
            raise ValueError(f"{key} 根因与逐案判定不符 {row['id']}")
        row.setdefault("trace", {})[key] = dict(hit=hit, evidence=evidence)
    tp = sum(row["trace"][key]["hit"] for row in rows)
    if roots or findings or tp != score["root_hits"]:
        raise ValueError(f"{key} 与冻结根因清单不符")
    return dict(key=key, title=selection["title"], show_in_matrix=selection.get("show_in_matrix", True),
                registry=score["registry_version"],
                cases=len(score["cases"]), tp=tp, fn=len(rows) - tp, warnings=score["case_warning_count"],
                partial=score["case_status"].get("partial", 0), false_alarms=score["alarm_classes"].get("fp", 0))


def load_precision(exp, selection):
    raw = (exp / selection["evaluation"]).read_bytes()
    if sha256(raw).hexdigest() != selection["sha256"]:
        raise ValueError("整体 Precision 冻结结果哈希不符")
    return json.loads(raw)


def comparison_precision(score, rows, trace, columns):
    hits = {"scanner": [r["id"] for r in rows if r["hits"]],
            "actaint": [r["id"] for r in rows if r["actaint"]["hit"]]}
    for arm in trace:
        if arm["show_in_matrix"]:
            key = arm["key"]
            hits[key] = [r["id"] for r in rows if r["trace"][key]["hit"]]
    if set(score["arms"]) != set(hits) or score["gt_roots"] != len(rows):
        raise ValueError("Precision 评估组或 GT 范围与整体表不符")
    result = {}
    for key, root_ids in hits.items():
        arm = score["arms"][key]
        identity = json.dumps(sorted(root_ids), ensure_ascii=False, separators=(",", ":")).encode()
        tp, fp = len(root_ids), arm["fp_unique"]
        if (arm["gt_ids_sha256"] != sha256(identity).hexdigest() or arm["tp"] != tp
                or arm["precision"] != [tp, tp + fp] or fp < 0 or arm["pending"] < 0):
            raise ValueError(f"{key} Precision 与冻结命中集合或误报分母不符")
        result[key] = dict(tp=tp, fp=fp, pending=arm["pending"])
    for key, review in score.get("detector_reviews", {}).items():
        column = columns[key]
        entries = review["entries"]
        column.update(fp=review["fp"], precision_scope="已裁决", reassessment=entries)
        counts = column.get("alarm_counts")
        if counts is None:
            continue
        by_entry = {item["entry"]: item for item in entries}
        previous = [alarm for alarm in column["unmatched"] if alarm["status"] == "pending"]
        if len(by_entry) != len(entries) or set(by_entry) != {alarm["entry"] for alarm in previous}:
            raise ValueError(f"{key} 待裁报警与本轮复核不符")
        for alarm in previous:
            item = by_entry[alarm["entry"]]
            label = {"fp": "FP", "extra_confirmed": "external", "pending": "pending",
                     "registered_tp": "discovery"}[item["status"]]
            if label == "discovery":
                claim = score["discoveries"][item["root"]]
                if claim["detector"] != key or claim["entry"] != item["entry"]:
                    raise ValueError("补录 GT 与原始报警入口不符")
            counts["pending"] -= 1
            counts[label] = counts.get(label, 0) + 1
            alarm.update(status=label, reason=item["reason"])
    return result, score.get("review_summary", [])


def e1_target_revision(root, manifest, selection, base, by_finding):
    raw = (root / "experiments" / selection["evaluation"]).read_bytes()
    if sha256(raw).hexdigest() != selection["sha256"]:
        raise ValueError("E1 目标集重评分数的指纹不符")
    score = json.loads(raw)
    if manifest["registry_version"] < score["registry_version"]:
        return None
    targets = score["target_findings"]
    root_id = score["root"]
    case_id, finding = root_id.rsplit("/", 1)
    if (set(targets) != set(base["targets"]) | {root_id} or root_id in by_finding
            or any(by_finding[f]["id"] != gt for gt in base["targets"] for f in targets[gt])
            or targets[root_id] != [root_id] or score["column"] != base["key"]
            or score["family_result"] != "TP" or score["tp"] != base["tp"] + 1
            or score["target_alarms"] != base["alarm_counts"]["target"] + 1
            or (score["fn"], score["fp"]) != (base["fn"], base["fp"])):
        raise ValueError("E1 目标重评与原目标、报警或根因计数不符")
    case, = (c for c in manifest["cases"] if c["case_id"] == case_id and c["status"] == "classified")
    meta = frozen_case_metadata(root, case)
    ref, = (f for f in meta["evaluation_reference"]["judge"] if f["id"] == finding)
    item = dict(case=case_id, finding=finding, project=meta["project"], title=meta["title"], description=ref["description"])
    row = dict(id=root_id, items=[item], hits={base["key"]: ["target", score["reason"]]},
               evaluated=[base["key"], "entitlement-credit"],
               notes={"entitlement-credit": "实验 277 的 E3 静态候选未包含该入口。"})
    column = dict(base, targets=list(targets), tp=score["tp"],
                  alarm_counts={**base["alarm_counts"], "target": score["target_alarms"]},
                  cohort="原开发集与 Bean 单案补测", version=base["version"] + " · 278 重评",
                  note="原开发集 6/6。Bean V-1 在实验 277 命中后经用户确认归入 E1，当前目标集 7/7。")
    return dict(registry=score["registry_version"], row=row, column=column)


def evaluation_manifest(root, manifest):
    pending = manifest.get("pending_review")
    if pending:
        transfer = read(root / pending["transfer_receipt"])
        if transfer["registry_after"] == manifest["registry_version"]:
            snapshot = transfer["active_case_snapshot"]
            raw = gzip.decompress((root / snapshot["path"]).read_bytes())
            if sha256(raw).hexdigest() != snapshot["sha256"]:
                raise ValueError("待复核材料转存时的正式案例快照指纹不符")
            frozen = json.loads(raw)
            if frozen["registry_version"] != snapshot["version"] or frozen["cases"] != manifest["cases"]:
                raise ValueError("正式案例与转存时记录的评测范围不一致")
            return frozen
    return manifest


def collect(root, manifest):
    manifest = evaluation_manifest(root, manifest)
    current_manifest = manifest
    config = read(HERE / "coverage-versions-r256.json")
    if manifest["registry_version"] != config["registry"]:
        restoration = manifest.get("restored_registry", {})
        imports = [run for run in manifest.get("case_imports", [])
                   if run["registry_before"] == config["registry"]
                   and run["registry_after"] == manifest["registry_version"]]
        restored = (not imports and 0 < restoration.get("applied_in", 0) <= manifest["registry_version"]
                    and restoration.get("version") == config["registry"])
        if restored:
            path, digest = restoration["snapshot"], restoration["sha256"]
        else:
            if len(imports) != 1:
                raise ValueError("覆盖评估清单与 GT 版本不一致，请更新选版和身份映射")
            path, digest = imports[0]["registry_before_snapshot"], imports[0]["registry_before_sha256"]
        data = gzip.decompress((root / path).read_bytes())
        if sha256(data).hexdigest() != digest:
            raise ValueError("冻结评测清单哈希不符")
        frozen = json.loads(data)
        if frozen["registry_version"] != config["registry"]:
            raise ValueError("冻结评测清单版本不符")
        if restored and not matches_frozen_cases(manifest["cases"], frozen["cases"]):
            raise ValueError("恢复后的案例清单与冻结评测样本不一致")
        manifest = frozen
    exp = root / "experiments"
    precision_score = load_precision(exp, config["precision"])
    if precision_score["registry_version"] != manifest["registry_version"]:
        raise ValueError("Precision 与 GT 清单版本不一致")
    discoveries = precision_score.get("discoveries", {})
    columns = {}
    for key, title, version, question, report, note in config["columns"]:
        columns[key] = dict(key=key, title=title, version=version, question=question,
                            report=report, note=note, fp=None, targets=set())
    ledger = read(root / "misc/planning/detector-gt-coverage-r235.json")["mechanisms"]
    previous = read(exp / "142-receiver-taint-output-budget/finding-rescore-r236.json")
    revision = read(exp / "142-receiver-taint-output-budget/finding-rescore-r237.json")
    admitted = {r["frozen_alarm_root"]: r["ground_truth_id"] for r in (previous, revision)}
    role_review = read(exp / columns["role"]["report"])
    substep_admissions = read(exp / "86-full-detector-e2e/substep-finding-rescore-r241.json")
    added = {finding: admission for review in (role_review, substep_admissions)
             for finding, admission in review["admitted_findings"].items()}
    for finding_id in [*admitted.values(), *added, *discoveries]:
        ledger.append(dict(mechanism_id=finding_id, findings=[finding_id], baseline_evidence=[], guard_confirmations=[]))
    catalog = {}
    for case in manifest["cases"]:
        if case["status"] != "classified":
            continue
        meta = frozen_case_metadata(root, case)
        for f in meta["evaluation_reference"]["judge"]:
            name = f["id"]
            catalog[f"{case['case_id']}/{name}"] = dict(case=case["case_id"], project=meta["project"],
                finding=name, description=f["description"], title=meta["title"] if name == case["ref"] or len(meta["evaluation_reference"]["judge"]) == 1 else "")
    rows = []
    by_finding = {}
    for finding_id, admission in added.items():
        if "original_report" in admission:
            catalog[finding_id]["original_report"] = admission["original_report"]
    for record in ledger:
        finds = record["findings"]
        items = [catalog[f] for f in finds]
        row = dict(id=str(record["mechanism_id"]), items=items, hits={})
        if row["id"] in discoveries:
            claim = discoveries[row["id"]]
            row["hits"][claim["detector"]] = ["discovery", claim["reason"]]
        rows.append(row)
        for f in finds:
            if f in by_finding:
                raise ValueError(f"重复归组 {f}")
            by_finding[f] = row
        for label in record["baseline_evidence"]:
            col, status = LABELS[label]
            if col in ("substep", "debit", "order"):
                continue  # These selected versions use their own adjudications.
            row["hits"][col] = [status, label + " · " + "、".join(finds)]
        if record["guard_confirmations"]:
            row["hits"]["guard"] = ["target", "确认回执 " + "、".join(record["guard_confirmations"])]
    if set(catalog) != set(by_finding) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("根因清单未完整映射当前登记 finding")
    apply_business_config_review(exp, columns["business-config-address"], by_finding)
    apply_substep_review(exp, columns["substep"], rows)
    apply_pair_review(exp, columns["pair"], by_finding)
    groups = config["groups"]
    occupied = set()
    keys = list(columns)
    for group in groups:
        members = group["members"]
        start = keys.index(members[0])
        if members != keys[start:start + len(members)] or occupied.intersection(members):
            raise ValueError(f'大类子列必须连续且只出现一次 {group["title"]}')
        occupied.update(members)
    apply_economic_review(exp, columns, by_finding, config["economic_release_registry"])
    cross_score = apply_cross_review(exp, columns["cross"], by_finding)
    ref = read(exp / "86-full-detector-e2e/reference.json")
    entry_reviews = read(exp / "86-full-detector-e2e/adjudications.json")
    columns["role"]["targets"] = set(ref["role"])
    apply_entry_review(exp, config["registry"], columns["role"], by_finding, entry_reviews, role_review)
    forward = read(exp / "108-forward-recall-retest/target-review.json")
    for task, review in forward.items():
        row = by_finding[review["case_id"] + "/" + review["target_finding"]]
        # The Decent entry is an explicitly conditional sixth control (exp. 108).
        if review["case_id"] != "decent-utb-m3":
            columns["forward"]["targets"].add(row["id"])
        row.setdefault("notes", {})["forward"] = review["reason"] + " · " + task
        if review["root_match"]:
            row["hits"]["forward"][1] = row["notes"]["forward"]
        elif review.get("other_finding"):
            other = by_finding[review["case_id"] + "/" + review["other_finding"]]
            other["hits"]["forward"][1] = row["notes"]["forward"]
    for row in rows:
        hit = row["hits"].get("role")
        if hit and hit[0] == "target":
            for task in ref["role"][row["id"]]:
                if task in entry_reviews and entry_reviews[task]["status"] == "target":
                    hit[1] += "\n" + entry_reviews[task]["reason"] + " · " + task
        if row["id"] == "80":
            row.setdefault("notes", {})["cross"] = "冻结目标 Decent M-02；已送审，裁决为证据不足，计入 FN。"
        if row["id"] == "144":
            row.setdefault("notes", {})["cross"] = "冻结目标 Vader M-01，正常分流暂缓，未进入终审，计入 FN。"
        if row["id"] == "25":
            row.setdefault("notes", {})["identity"] = "BabySwap V-1 为 v28 最终裁决中的唯一漏报。"
    columns["identity"]["targets"].add("25")  # BabySwap V-1, registry 212 review
    columns["identity"]["fp"] = 2
    init = read(exp / columns["init"]["report"])
    columns["init"]["fp"] = init["metrics"]["FP"]
    for finding in read(exp / "113-init-opportunity-replay/scores.json")["findings"]:
        row = by_finding[finding["case_id"] + "/" + finding["finding_id"]]
        columns["init"]["targets"].add(row["id"])
        if finding["hits"]:
            row["hits"]["init"][1] += "\n" + finding["case_id"] + " · 确认项 " + "、".join(finding["hits"])
    for decision in init["decisions"]:
        if decision["status"] == "TP":
            columns["init"]["targets"].add(by_finding[decision["gt"]]["id"])
        if decision.get("gt") and decision["status"] in ("TP", "Other_TP"):
            by_finding[decision["gt"]]["hits"]["init"][1] += "\n" + decision["reason"]
    columns["guard"]["targets"] = {str(r["mechanism"]) for r in
        read(exp / columns["guard"]["report"])["original_targets"]}
    columns["guard"]["fp"] = 0  # 138 full adjudication, no confirmed false alarm
    for key, column in columns.items():
        hits = {r["id"] for r in rows if r["hits"].get(key, [None])[0] == "target"}
        if key == "identity":
            column["targets"].update(hits)
        if not hits <= column["targets"] or not column["targets"] <= {r["id"] for r in rows}:
            raise ValueError(f"目标集合不匹配 {key}")
        discoveries_hit = sum(r["hits"].get(key, [None])[0] == "discovery" for r in rows)
        column.update(tp=len(hits) + discoveries_hit, discoveries=discoveries_hit, fn=len(column["targets"] - hits),
                      other=sum(r["hits"].get(key, [None])[0] == "other" for r in rows) + column.get("external_other", 0))
        column["targets"] = sorted(column["targets"])
    for field, metric in (("tp", "TP"), ("fp", "FP"), ("fn", "FN"), ("other", "Other_TP")):
        if columns["cross"][field] != cross_score[metric]:
            raise ValueError(f"跨合约基线不一致 {metric}")
    actaint = apply_actaint(exp, config["actaint"], rows)
    trace = [apply_trace(exp, arm, rows) for arm in config["trace"]]
    precision, reviewed_claims = comparison_precision(precision_score, rows, trace, columns)
    return dict(registry=config["registry"], rows=rows, columns=list(columns.values()), groups=groups,
                actaint=actaint, trace=trace, precision=precision, reviewed_claims=reviewed_claims,
                e1_revision=e1_target_revision(root, current_manifest, config["e1_target_revision"],
                                               columns["debit"], by_finding))


def precision_member(member):
    if isinstance(member, str):
        return member
    return " · ".join(str(member[key]) for key in ("detector", "entry", "alarm") if key in member)


def build(root, dist, manifest):
    from scanner.results import load_results, write_page

    cohort, scores, current = load_results(root)
    if cohort["registry_version"] == manifest["registry_version"]:
        write_page(dist, cohort, scores, current, workbench=True)
        return

    manifest = evaluation_manifest(root, manifest)
    data = collect(root, manifest)
    config = read(HERE / "coverage-versions-r256.json")
    supporting = config["supporting_reports"]
    folder = dist / "coverage"
    folder.mkdir(exist_ok=True)
    data["case_supplements"] = []
    for item in config.get("case_supplements", []):
        supplement = read(root / "experiments" / item["results"])
        if supplement["registry_version"] > manifest["registry_version"]:
            continue
        case = next(c for c in manifest["cases"] if c["case_id"] == supplement["case"])
        if case["status"] != "classified":
            continue
        title = f'{supplement["project"]} {supplement["finding"]}'
        href = f'coverage/{item["slug"]}.html'
        data["case_supplements"].append(dict(title=title, href=href))
        target = supplement["detector_target"] or "未归类"
        revision = data["e1_revision"]
        if revision and revision["row"]["id"] == f'{supplement["case"]}/{supplement["finding"]}':
            column = revision["column"]
            target = f'<a href="../coverage.html?detector={escape(column["key"])}">{escape(column["title"])}</a>（目标 TP）'
            arm, = (a for a in supplement["arms"] if a.get("detector") == "E1")
            arm["reason"] = revision["row"]["hits"][column["key"]][1] + " E3 的静态候选未包含 claim。"
        else:
            target = escape(target)
        sections = "".join(f'<article><h2>{escape(a["tool"])} · {escape(a["status"])}</h2>'
                           f'<p>{escape(a["reason"])}</p></article>' for a in supplement["arms"])
        (dist / href).write_text(
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)} · 单案补测</title><link rel="stylesheet" href="../assets/coverage.css"></head>'
            f'<body><main class="detail"><a href="../coverage.html">返回覆盖矩阵</a><h1>{escape(title)}</h1>'
            f'<p>Registry {supplement["registry_version"]} 单案补测。跨工具整体对比沿用 registry {data["registry"]}。</p>'
            f'<p>{escape(case["ground_truth"]["summary"])}</p>'
            f'<p>Detector 目标归属：{target}</p>{sections}</main></body></html>',
            encoding="utf-8")
    evaluation = root / "experiments" / config["precision"]["evaluation"]
    titles = {"scanner": "Scanner", "actaint": "ACTaint",
              **{arm["key"]: f'TRACE · {arm["title"]}' for arm in data["trace"]}}
    for key, arm in read(evaluation)["arms"].items():
        ledger = (evaluation.parent / arm["ledger"]).read_bytes()
        if sha256(ledger).hexdigest() != arm["ledger_sha256"]:
            raise ValueError(f"{key} 误报组明细哈希不符")
        sections = []
        for group in json.loads(ledger)["groups"]:
            members = "".join(f"<li>{escape(precision_member(member))}</li>" for member in group["members"])
            sections.append(f'<section><h2>{escape(group["project"])} · {escape(group["claim"])}</h2>'
                            f'<p>{escape(group["reason"])}</p><details><summary>来源记录'
                            f'（{len(group["members"])}）</summary><ul>{members}</ul></details></section>')
        title = escape(titles[key]) + " · 独立误报"
        (folder / f"precision-{key}.html").write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><link rel="stylesheet" href="../assets/coverage.css"><main class="detail">'
            f'<a href="../coverage.html?table=overall">返回整体对比</a><h1>{title}</h1>'
            f'<p>{len(sections)} 个独立误报。每组列出同一作用对象、授权主张和后果的来源记录。</p>'
            f'{"".join(sections)}</main></html>', encoding="utf-8")
    for c in data["columns"]:
        source = root / "experiments" / c["report"]
        attachments = []
        for path in supporting[c["key"]]:
            content = (root / "experiments" / path).read_text(encoding="utf-8")
            attachments.append(f'<details><summary>{escape(path)}</summary><pre>{escape(content)}</pre></details>')
        (folder / (c["key"] + ".html")).write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>冻结实验记录</title><link rel="stylesheet" href="../assets/coverage.css">'
            f'<main class="detail"><a href="../coverage.html?detector={c["key"]}">← Detector 详情</a><h1>冻结实验记录</h1>'
            f'<p>{escape(c["report"])}</p><h2>逐项证据</h2>{"".join(attachments)}'
            f'<h2>评测记录</h2><pre>{escape(source.read_text())}</pre></main></html>', encoding="utf-8")
    for name in ("coverage.js", "coverage.css"):
        shutil.copyfile(HERE / "frontend" / name, dist / "assets" / name)
    shutil.copyfile(HERE / "frontend/coverage.html", dist / "coverage.html")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    (dist / "assets/coverage-data.js").write_text("window.COVERAGE = " + payload + ";\n", encoding="utf-8")
