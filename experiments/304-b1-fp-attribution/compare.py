"""Attribute the closed formal-cohort B1 FP ledger using frozen runs only."""
import argparse
import bisect
import gzip
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
STATIC = EX / "99-initialization-audit" / "syntax-fix"
REPLAY = EX / "113-init-opportunity-replay"
FULL = EX / "284-scanner-audit-scope"
DEV = EX / "301-overgrant-evaluation-r412"
CURRENT = EX / "303-scanner-037-full-rescan"
sys.path.insert(0, str(REPLAY))
import replay113  # The frozen serializer and case-path masking used in the development run.

# Manually reviewed reasons in the frozen 303 ledger. These labels describe FP
# adjudication, separately from where the historical detection paths diverged.
ATOMIC_CREATION = {
    "YieldAccount.initialize", "TimelockRewardDistributionTokenImpl.__TimelockRewardDistributionToken_init",
    "XTokenUpgradeable.__XToken_init", "StakingNativeToken.initialize", "StakingToken.initialize",
    "BathToken.initialize",
}
NO_PROTECTED_CHOICE = {"MoneyMarketHook.initialize", "InitOracle.initialize"}
TOKENS = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'"""
    r"""|[a-zA-Z_$][\w$]*|[0-9][\w.]*|>>=|<<=|=>|==|!=|>=|<=|&&|\|\||\+\+|--|<<|>>|\*\*|[+*/%&|^\-]=|\S"""
)
LABEL = {
    "scope": "扩围新增实现",
    "prior_fp": "开发时已计 FP",
    "prior_duplicate": "开发时已报，合并重复",
    "prior_gt": "开发时已报，归入 GT",
    "evidence_flip": "同一入口，终审反转",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rel(path):
    return str(path.relative_to(ROOT))


def raw(path):
    data = path.read_bytes()
    return gzip.decompress(data) if path.suffix == ".gz" else data


def read(path):
    return json.loads(raw(path))


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


@lru_cache(maxsize=180)
def functions(path, expected_sha):
    """Index declarations inside real Solidity types, including types in flattened bundles."""
    data = raw(path)
    assert sha(data) == expected_sha, path
    source = data.decode("utf-8-sig")
    newlines = [i for i, c in enumerate(source) if c == "\n"]
    matches = [m for m in TOKENS.finditer(source) if not m[0].startswith(("//", "/*"))]
    t = [m[0] for m in matches]
    ends, stack = {}, []
    for i, token in enumerate(t):
        if token == "{":
            stack.append(i)
        elif token == "}":
            ends[stack.pop()] = i
    assert not stack, path
    result = defaultdict(list)
    i = 0
    while i < len(t):
        if t[i] not in {"contract", "interface", "library"}:
            i += 1
            continue
        kind, contract = t[i:i+2]
        start = t.index("{", i + 2)
        j = start + 1
        while j < ends[start]:
            if t[j] == "{":
                j = ends[j] + 1
            elif t[j] == "function" and t[j+1] != "(":
                end = j + 2
                while t[end] not in ("{", ";"):
                    end += 1
                stop = ends[end] + 1 if t[end] == "{" else end + 1
                result[contract, t[j+1]].append({
                    "kind": kind, "line": bisect.bisect_left(newlines, matches[j].start()) + 1,
                    "body_sha256": sha("\0".join(t[end:stop]).encode()) if t[end] == "{" else None,
                    "declaration_sha256": sha("\0".join(t[j:stop]).encode()),
                })
                j = stop
            else:
                j += 1
        i = ends[start] + 1
    return result


def old_units(scope, cases):
    labels = {u["project"] for u in scope["units"] if any(
        f.startswith("datasets/" + case + "/") for f in u["paths"] for case in cases)}
    assert len(labels) == 1, (labels, cases)
    project = labels.pop()
    units = []
    for u in scope["units"]:
        if u["project"] != project:
            continue
        assert not u["dependency_only"], u
        path = next(ROOT / f for f in u["paths"] if (ROOT / f).is_file()
                    and sha((ROOT / f).read_bytes()) == u["sha"])
        units.append({"sha256": u["sha"], "path": rel(path), "registered_paths": u["paths"]})
    return project, units


def old_ledger_at_entry(project, entry, old_matrix, old_manifest, packets, reviews, final):
    records = []
    for index, row in enumerate(old_matrix):
        if row["project"] != project:
            continue
        for i, d in enumerate(row["decisions"]):
            if d["entry"] != entry:
                continue
            key = f"{index}/{i}"
            path = REPLAY / "receipts" / (row["id"] + "-review.json")
            receipt = read(path)
            assert receipt["request_sha256"] == old_manifest["requests"][row["id"]]
            packet = packets[index]
            assert packet["input"]["opportunity_id"] == row["id"]
            body = replay113.transport.payload(replay113.mask(packet["input"]), packet["instructions"],
                                               replay113.MODEL, packet["schema"])
            assert sha(replay113.transport.encode(body)) == receipt["request_sha256"]
            answer = next(x for x in receipt["answer"]["decisions"] if x["entry_id"] == d["entry_id"])
            assert all(d[k] == v for k, v in answer.items())
            scoring = next((x for x in final if key in x["claims"]), reviews.get(key))
            records.append({"key": key, "receipt": rel(path), "wire": receipt["request_sha256"],
                            "source": d["source"], "window": d["creation_window"], "line": d["line"],
                            "authorization": d["authorization"], "effect": d["effect"], "scoring": scoring})
    return records


def intermediate(reports, alert, wire):
    found, frontends = [], []
    for meta, report in reports:
        block = report["detectors"]["B1"]
        frontends.append({"report": rel(FULL / meta["path"]), "status": block["frontend_status"],
                          "candidates": block["candidates"]})
        for i, item in enumerate(block["items"]):
            if (item["contract"], item["entry"]) != (alert["contract"], alert["entry"]):
                continue
            sources = [s["sha256"] for s in report["sources"] if s["path"] == item["path"]]
            if alert["source_sha256"] not in sources:
                continue
            wires = [s["request_sha256"] for s in item["stages"] if s["stage"] == "taint"]
            found.append({"report": rel(FULL / meta["path"]), "item": i, "status": item["status"],
                          "wires": wires, "same_wire": wire in wires, "same_answer": item.get("answer") == alert["answer"],
                          "decisions": [{"source": d["source"], "window": d["creation_window"], "effect": d["effect"]}
                                        for d in (item.get("answer") or {}).get("decisions", [])]})
    if any(x["same_wire"] and x["same_answer"] and x["status"] == "confirmed" for x in found):
        state = "identical"
    elif any(x["status"] == "confirmed" for x in found):
        state = "prior_confirmed"
    else:
        assert not found and all(x["status"] == "unavailable" for x in frontends), (frontends, found)
        state = "frontend_unavailable"
    return {"state": state, "items": found, "frontends": frontends}


def source_archive(source_sha, run):
    return next(d / "sources" / source_sha[:2] / (source_sha + ".gz") for d in (run, CURRENT)
                if (d / "sources" / source_sha[:2] / (source_sha + ".gz")).is_file())


def context_fact(packet):
    excerpts = [e for a in packet["anchor_contexts"] for e in a["archived_source_excerpts"]]
    return {"entries": len(packet["entries"]), "declarations": len(packet["declarations"]), "excerpts": [
        {"file": e["file"], "symbol": e["symbol"], "line": e["start"]} for e in excerpts],
        "symbols_present_in_packet": {k: k in json.dumps(packet) for k in
                                      ("createVault", "deployVault", "BeaconProxy", "initWallet", "initMultiowned")}}


def build():
    pins = {}

    def frozen(path):
        if rel(path) not in pins:
            pins[rel(path)] = sha(path.read_bytes())
        return read(path)

    old_scope = frozen(STATIC / "scope.json")
    static = frozen(STATIC / "entries.json")
    old_matrix = frozen(REPLAY / "matrix.json")
    old_manifest = frozen(REPLAY / "manifest.json")
    packets = frozen(REPLAY / "packets.json")
    assert pins[rel(REPLAY / "packets.json")] == old_manifest["source_inputs_sha256"]
    reviews = frozen(REPLAY / "claim-review.json")
    family_release = frozen(REPLAY / "family-results-r235.json")
    old_scores = family_release["decisions"]
    dev = frozen(DEV / "results.json")
    dev_config = frozen(DEV / "manifest.json")
    ledger = frozen(ROOT / dev_config["fp_ledgers"]["scanner"])["groups"]
    full = frozen(FULL / "scores.json")
    config = frozen(CURRENT / "manifest.json")
    current = frozen(CURRENT / "scores.json")
    jobs = frozen(CURRENT / "projects.json")
    for path, expected in ((STATIC.parent / "registry-213.json.gz", old_scope["registry_sha256"]),
                           (ROOT / config["registry_snapshot"], config["registry_sha256"])):
        assert sha(raw(path)) == expected
        pins[rel(path)] = sha(path.read_bytes())
    cohort = ROOT / config["cohort"]
    assert sha(cohort.read_bytes()) == config["fingerprints"][rel(cohort)]
    pins[rel(cohort)] = config["fingerprints"][rel(cohort)]
    release_dir = EX / "302-downstream-context-retest"
    release = frozen(release_dir / "manifest.json")
    assert release["scanner_sha256"] == config["implementation"]
    product_archive = release_dir / "scanner-0.3.7.zip"
    pins[rel(product_archive)] = sha(product_archive.read_bytes())
    with ZipFile(product_archive) as product:
        for name in ("scanner/rules/112-build.cjs", "scanner/init_review.py", "scanner/review.py"):
            tracked = ROOT / "Scanner" / name
            assert tracked.read_bytes() == product.read(name)
            pins[rel(tracked)] = sha(tracked.read_bytes())
    for path in (EX / "101-creation-evidence-delivery" / "packets.json",
                 EX / "112-init-opportunity-review" / "build.cjs"):
        pins[rel(path)] = sha(path.read_bytes())
    overrides = {j: CURRENT / name for name in ("compiler-retest", "runtime-retest")
                 for j in frozen(CURRENT / name / "projects.json")}
    groups = current["claim_groups"]["paper"]["fp_groups"]
    selected = defaultdict(list)
    for key, members in groups.items():
        for j, aid, det in members:
            if det == "B1":
                selected[j].append((aid, key, sorted({d for _, _, d in members})))
    assert sum(map(len, selected.values())) == len({g for rows in selected.values() for _,g,_ in rows}) == 56
    units_by_project, records = {}, []
    for j, targets in sorted(selected.items()):
        job = jobs[j]
        project, units = old_units(old_scope, job["cases"])
        units_by_project[project] = units
        run = overrides.get(j, CURRENT)
        alerts = {a["id"]: a for a in frozen(CURRENT / "alerts" / (j + ".json"))["alerts"]}
        judgments = frozen(CURRENT / "judgments" / (j + ".json"))
        profiles = {n: frozen(run / "runs" / j / f"profile-{n}.json.gz")
                    for n in {n for aid, _, _ in targets for n, _ in alerts[aid]["locations"]}}
        outcomes = {(o["profile"], o["index"]): o for o in frozen(run / "outcomes" / (j + ".json.gz"))["items"]
                    if o["detector"] == "B1"}
        earlier = []
        for meta in full["reports"].values():
            if set(job["cases"]) & set(meta["cases"]):
                path = FULL / meta["path"]
                profile = frozen(path)
                assert pins[rel(path)] == meta["sha256"]
                earlier.append((meta, profile))
        for aid, group, detectors in sorted(targets, key=lambda r: (alerts[r[0]]["path"], alerts[r[0]]["line"])):
            a, judgment = alerts[aid], judgments[aid]
            c, fn = a["contract"], a["entry"]
            key = (c, fn)
            entry = ".".join(key)
            f = source_archive(a["source_sha256"], run)
            definition, = [d for d in functions(f, a["source_sha256"])[key] if d["line"] == a["line"]]
            assert definition["body_sha256"]
            old_defs = []
            name_neighbours = []
            for u in units:
                inventory = functions(ROOT / u["path"], u["sha256"])
                for d in inventory.get(key, []):
                    old_defs.append({**d, "file": u["path"], "source_sha256": u["sha256"],
                                     "same_body": d["body_sha256"] == definition["body_sha256"],
                                     "same_declaration": d["declaration_sha256"] == definition["declaration_sha256"]})
                for (owner, name), ds in inventory.items():
                    if owner != c and name == fn and any(d["body_sha256"] == definition["body_sha256"] for d in ds):
                        name_neighbours.append({"type": owner, "file": u["path"]})
            static_entries = [i for e in static if e["project"] == project for i in e["instances"]
                              if (i["contract"], i["fn"]) == key]
            historical = old_ledger_at_entry(project, entry, old_matrix, old_manifest, packets, reviews, old_scores)
            for h in historical:
                path = ROOT / h["receipt"]
                pins[h["receipt"]] = sha(path.read_bytes())
            (n, i), = a["locations"]
            item = profiles[n]["detectors"]["B1"]["items"][i]
            assert any(s["role"] == "production" and s["path"] == a["path"] and s["sha256"] == a["source_sha256"]
                       for s in profiles[n]["sources"])
            outcome = outcomes[n,i]
            assert outcome["status"] == "confirmed" and outcome["answer"] == a["answer"]
            assert item["review_task_id"] == a["task_id"] and (item["contract"], item["entry"]) == key
            stage, = outcome["stages"]
            assert stage["stage"] == "taint"
            wire = stage["request_sha256"]
            request = run / "requests" / wire[:2] / (wire + ".json")
            req = frozen(request)
            receipt = run / "receipts" / stage["cache_key"] / (wire + ".json")
            stored = frozen(receipt)
            assert pins[rel(receipt)] == req["sha256"] and stored["wire_sha256"] == wire
            answer, = [json.loads(c["text"]) for m in stored["response"]["output"] if m["type"] == "message"
                       for c in m["content"] if c["type"] == "output_text"]
            assert answer == a["answer"]
            task = item["task"]
            assert json.loads(stored["request"]["input"]) == task
            ids = {d["id"] for d in task["declarations"] if d["contract"] == c and d["line"] == a["line"]}
            entry_decisions = [d for d in a["answer"]["decisions"] if d["entry_id"] in ids]
            assert entry_decisions and all(d["source"] == "established" for d in entry_decisions), entry
            extra = {}
            if not any(d["body_sha256"] for d in old_defs):
                assert not static_entries and not historical, entry
                category = "scope"
                if entry in ATOMIC_CREATION:
                    extra["new_scope_adjudication"] = "atomic_creation"
                elif entry in NO_PROTECTED_CHOICE:
                    extra["new_scope_adjudication"] = "no_protected_choice"
                else:
                    extra["new_scope_adjudication"] = "unsubstantiated_on_production_instance"
            else:
                assert any(d["same_body"] for d in old_defs) and static_entries and historical, (entry,old_defs)
                positive = [h for h in historical if h["source"] == "established"]
                if not positive:
                    assert entry == "NFTXVaultUpgradeable.__NFTXVault_init"
                    category = "evidence_flip"
                    old_index = int(historical[0]["key"].split("/")[0])
                    extra["old_packet"] = context_fact(packets[old_index]["input"])
                    extra["current_packet"] = context_fact(task)
                    factory, = [s for s in profiles[n]["sources"] if s["role"] == "production" and
                                s["path"].endswith("/NFTXVaultFactoryUpgradeable.sol")]
                    archived = source_archive(factory["sha256"],run)
                    factory_source = raw(archived)
                    assert sha(factory_source) == factory["sha256"]
                    lines = factory_source.decode().splitlines()
                    new_at, = (k for k,line in enumerate(lines,1) if "new BeaconProxy(" in line)
                    assert "__NFTXVault_init(" in lines[new_at]
                    extra["current_factory"] = {**factory, "archive":rel(archived), "create_line":new_at,
                                                "init_line":new_at+1}
                elif any((h["scoring"] or {}).get("status") == "FP" for h in positive):
                    category = "prior_fp"
                elif any((h["scoring"] or {}).get("status") == "TP" for h in positive):
                    category = "prior_gt"
                    old_index = int(positive[0]["key"].split("/")[0])
                    extra["old_packet"] = context_fact(packets[old_index]["input"])
                    extra["current_packet"] = context_fact(task)
                else:
                    assert all(h["scoring"]["index"] == "duplicate" for h in positive)
                    category = "prior_duplicate"
            # The three cross-version aliases are adjudicated against the historical claim text.
            alias = {"Unlock.initializeProxyAdmin": "Unlock/admin-trigger",
                     "leveragedPool.initialize": "Phoenix Finance / leveragedPool/version-init",
                     "NFTXVaultUpgradeable.__NFTXVault_init": "nftx-child-vault-init"}.get(entry)
            ledger_group = next((x for x in ledger if x["id"] == alias), None)
            assert bool(ledger_group) == bool(alias)
            middle = intermediate(earlier, a, wire)
            if middle["state"] == "identical":
                prior_receipt = FULL / "receipts" / stage["cache_key"] / (wire + ".json")
                assert sha(prior_receipt.read_bytes()) == req["sha256"]
                pins[rel(prior_receipt)] = req["sha256"]
                middle["identical_receipt"] = rel(prior_receipt)
            judgment_path = CURRENT / "judgments" / (j + ".json")
            judgment_line, = [ln for ln,s in enumerate(judgment_path.read_text().splitlines(),1)
                              if s.strip().startswith('"' + aid + '":')]
            records.append({
                "project": project, "job": j, "entry": entry, "group": group, "detectors": detectors,
                "category": category, "old_declarations": old_defs, "same_named_body_in_other_types": name_neighbours,
                "old_static_entries": static_entries, "old_terminal": historical, "old_system_group": ledger_group,
                "scanner_032": middle, "scanner_037": {
                    "candidate": {"file": a["path"], "source_sha256": a["source_sha256"], "source_archive": rel(f),
                                  "line": a["line"], **definition},
                    "alert_id": aid, "task_id": a["task_id"], "profile": n, "item": i, "wire": wire,
                    "receipt": rel(receipt), "entry_decisions": [{"window":d["creation_window"], "effect":d["effect"]}
                                                                 for d in entry_decisions],
                    "judgment_path": rel(judgment_path), "judgment_line": judgment_line, "judgment": judgment}, **extra})
    old_ether = next(x for x in ledger if x["id"] == "EtherCartel/post-start-market-balance")
    ej = next(j for j,v in jobs.items() if v.get("project") == "EtherCartel")
    ea, = [a for a in frozen(CURRENT / "alerts" / (ej+".json"))["alerts"] if a["detector"] == "B1"]
    e_judgment = frozen(CURRENT / "judgments" / (ej+".json"))[ea["id"]]
    assert e_judgment["matches"] == ["60"] and not e_judgment["fp_groups"]
    e_decs = {d["id"]: d for d in frozen(CURRENT / "runs" / ej / "profile-1.json.gz")
              ["detectors"]["B1"]["items"][ea["locations"][0][1]]["task"]["declarations"]}
    ether = {"old": old_ether, "current_alert": ea["id"], "current_judgment": e_judgment,
             "current_decisions": [{"source": d["source"], "effect":d["effect"],
                                    "declaration":e_decs[d["entry_id"]]["source"].split("(")[0]}
                                   for d in ea["answer"]["decisions"]]}
    expanded = [r for r in records if r["category"] == "scope"]
    assert all(r["scanner_032"]["state"] == "identical" for r in expanded)
    assert ATOMIC_CREATION | NO_PROTECTED_CHOICE <= {r["entry"] for r in expanded}
    assert all(any(d["same_declaration"] for d in r["old_declarations"]) for r in records if r["old_terminal"])
    summary = {
        "development_system_fp": dev["tools"]["scanner"]["fp"], "current_system_fp": current["statistics"]["paper"]["fp"],
        "development_b1_fp": dev["detectors"]["init"]["fp"], "current_b1_fp": len(records),
        "categories": dict(Counter(r["category"] for r in records)),
        "intermediate": dict(Counter(r["scanner_032"]["state"] for r in records)),
        "b1_only": sum(r["detectors"] == ["B1"] for r in records),
        "already_system_fp": sum(bool(r["old_system_group"]) for r in records),
        "new_to_system_and_only_b1": sum(not r["old_system_group"] and r["detectors"] == ["B1"] for r in records),
        "expanded_projects": dict(Counter(r["project"] for r in expanded)),
        "expanded_adjudication": dict(Counter(r["new_scope_adjudication"] for r in expanded)),
        "expanded_window": dict(Counter(",".join(sorted({x["window"] for x in r["scanner_037"]["entry_decisions"]}))
                                        for r in expanded)),
        "registry_version": config["registry_version"], "historical_static_registry": old_scope["registry_version"],
        "development_replay_initial_evaluation_registry": old_manifest["evaluation_registry"],
        "b1_release_registry": family_release["registry_version"]}
    return {"summary":summary, "projects":units_by_project, "rows":records, "ethercartel":ether}, pins


def matrix(data):
    head = ["# B1 正式库 56 个独立 FP 逐项对照", "",
            "行号只用于本表。各行按项目、源码路径和行排序。旧范围列查同项目全部冻结源码，包括展平文件中的类型。0.3.2 的“同回执”表示两次保存的请求与响应文件逐字节相同。“无实现”针对该项目、该合约的函数体。点击“裁决”可直接定位到这条告警。", "",
            "| 行 | 项目与入口 | 开发阶段证据 | 0.3.2 全项目扫描 | 0.3.7 定位及 FP 裁决 | 归因 |",
            "|---:|---|---|---|---|---|"]
    for n, r in enumerate(data["rows"],1):
        f = r["scanner_037"]
        d = f["candidate"]
        old = r["old_terminal"]
        if old:
            match = next(d for d in r["old_declarations"] if d["same_declaration"])
            source = f"[同一实现 L{match['line']}](../../{match['file']}#L{match['line']})"
            shown = source + " · " + "、".join(f"[{x['key']}](../../{x['receipt']}) {x['source']} / {x['window']}" for x in old)
        else:
            same_name = "（他型同体）" if r["same_named_body_in_other_types"] else ""
            shown = f"旧范围无此实现{same_name}；无候选"
        mid = r["scanner_032"]
        state = {"identical":"同回执，已报", "prior_confirmed":"同入口已报，请求不同",
                 "frontend_unavailable":"编译前端不可用"}[mid["state"]]
        earlier = mid["items"][0] if mid["items"] else mid["frontends"][0]
        label = f"{r['project']} · `{r['entry']}`"
        line = f"[源码包 L{d['line']}](../../{d['source_archive']}) · [Taint](../../{f['receipt']})"
        verdict = f"[裁决](../../{f['judgment_path']}#L{f['judgment_line']})"
        head.append(f"| {n} | {label} | {shown} | [{state}](../../{earlier['report']}) | {line} · {verdict} · {f['judgment']['basis']} | {LABEL[r['category']]} |")
    head += ["", "## 各项目的开发阶段源码范围", "",
             "以下为实验 99 入选源码，已逐文件核验 SHA-256。工程中同名函数、接口声明与具体合约的可执行实现分别检索。逐项的请求散列、源码散列、其他 Detector 和裁决见[证据明细](comparison.json)。", ""]
    for project, units in data["projects"].items():
        links = "、".join(f"[{Path(u['path']).name}](../../{u['path']})" for u in units)
        head.append(f"- {project}（{len(units)} 份） {links}")
    return "\n".join(head) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="重建本实验产物，默认只读比对")
    args = parser.parse_args()
    data, pins = build()
    manifest = {"experiment": 304, "question":"实验 303 正式库的 B1 FP 分别在哪个环节首次区别于开发评测？",
                "selection":"scores.claim_groups.paper.fp_groups 中含 B1 成员的全部独立主张",
                "identity":"项目、具体合约与函数、实现 token SHA-256、受保护的初设选择；在合约内对照回执的对应 entry_id",
                "controls":"冻结开发终审和家族复评，另用 0.3.2 的完整范围报告核对请求和裁决",
                "registry_version":data["summary"]["registry_version"], "models_invoked":[], "model_request_budget":0,
                "inputs_sha256":dict(sorted(pins.items())), "comparison_sha256":sha(encode(data).encode())}
    for path, value in ((HERE/"comparison.json",encode(data)), (HERE/"manifest.json",encode(manifest)),
                        (HERE/"MATRIX.md",matrix(data))):
        if args.write:
            path.write_text(value)
        else:
            assert path.read_text() == value, f"已保存产物与复算不符 {path}"
    print(encode(data["summary"]))


if __name__ == "__main__":
    main()
