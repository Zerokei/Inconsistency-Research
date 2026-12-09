"""Replay model receipts offline, check the root-by-root judgments, and optionally freeze the tables."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from prepare import EX, HERE, ROOT, canonical, digest, packet, read, save
from scanner import review as engine

STATUS = {"confirmed": "确认", "excluded": "排除", "unresolved": "未决", "filtered_decider": "Decider 暂缓",
          "review_failed": "回执校验失败", "max_output_tokens": "输出截断", "incomplete_task_context": "证据预检未通过"}


def verify():
    manifest = read(HERE / "manifest.json")
    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert digest(registry) == manifest["registry_sha256"]
    cases = {row["case_id"]: row for row in json.loads(registry)["cases"]}
    package = ROOT / "Scanner/scanner"
    assert digest(canonical({p.relative_to(package).as_posix(): digest(p.read_bytes()) for p in package.rglob("*")
                             if p.is_file() and p.suffix in {".py", ".cjs", ".json", ".txt"}})) == manifest["scanner_sha256"]
    for name, sha in manifest["sha256"].items():
        assert digest((ROOT / name).read_bytes()) == sha, name
    frozen = read(HERE / "review-results.json")
    cohort = read(HERE / "cohort.json")
    prior = read(EX / "285-target-gt-alignment/alignment.json")
    adjudication = read(HERE / "adjudications.json")
    assert set(adjudication) == set(cohort)
    assert set(frozen["results"]) == {pk for root in cohort.values() for pk in root["packets"]}
    assert len(frozen["results"]) == manifest["packets"]
    routes = {"taint": set(), "decider": set()}
    archive = {}
    for pk, result in frozen["results"].items():
        candidate = packet(pk)
        status, stages, answer = engine.review(candidate["detector"], candidate["item"], HERE / "receipts", False)
        assert (status, answer) == (result["status"], result["answer"]), pk
        assert read(HERE / "outcomes" / (pk + ".json")) == result
        assert len(stages) == len(result["stages"])
        for stage, recorded in zip(stages, result["stages"]):
            for name in ("stage", "request_sha256", "choice", "gate", "status", "reason", "cache_key", "model"):
                assert stage.get(name) == recorded.get(name), (pk, name)
            if "request_sha256" in stage:
                routes[stage["stage"]].add(stage["request_sha256"])
    counts = Counter()
    for stage, wires in routes.items():
        assert wires == set(frozen["stages"][stage]) and len(wires) <= manifest["limits"][stage]
        for wire in sorted(wires):
            path = HERE / "requests" / (wire + ".json")
            row = read(path)
            receipt = HERE / "receipts" / row["receipt"]
            assert read(receipt)["wire_sha256"] == wire and row["stage"] == stage
            if row["origin"] != "294":
                assert digest((ROOT / row["origin"]).read_bytes()) == row["origin_sha256"]
            else:
                assert row["transport"]["source"] == "live" and row["transport"]["request_sha256"] == wire
            counts[(stage, "new" if row["origin"] == "294" else "reused")] += 1
            archive[wire] = dict(receipt=digest(receipt.read_bytes()), provenance=digest(path.read_bytes()))
    assert set(archive) == {p.stem for p in (HERE / "requests").glob("*.json")}

    roots = {}
    for gt, spec in cohort.items():
        refs = []
        for ref in prior[gt]["findings"]:
            case, finding = ref.rsplit("/", 1)
            file = Path(cases[case]["directory"]) / "description/assets/evaluation-reference.json"
            reference = read(ROOT / file)
            sha = digest(canonical(reference))
            assert sha == cases[case]["evaluation_reference"]["sha256"], ref
            assert sum(row["id"] == finding for row in reference["findings"]) == 1
            refs.append(dict(finding=ref, path=file.as_posix(), sha256=sha))
        row = adjudication[gt]
        confirmed = {k for k in spec["packets"] if frozen["results"][k]["status"] == "confirmed"}
        def resolve(prefixes):
            items = []
            for prefix in prefixes:
                key, = [k for k in spec["packets"] if k.startswith(prefix)]
                items.append(key)
            assert len(items) == len(set(items))
            return set(items)
        same = resolve(row["same"])
        other = resolve(row.get("other", []))
        assert not same & other and same | other == confirmed, gt
        assert set(spec["development"]) == set(prior[gt]["development_hits"])
        assert not prior[gt]["current_hits"], gt
        paths = []
        for key in spec["packets"]:
            result = frozen["results"][key]
            item = packet(key)["item"]
            final = next((s for s in result["stages"] if s["stage"] == "taint"), None)
            receipt = str(Path("receipts") / final["cache_key"] / (final["request_sha256"] + ".json")) if final else None
            paths.append(dict(packet=key, detector=result["detector"], entry=item["entry"], path=item["path"], line=item["line"],
                              stages=[{k: s[k] for k in ("stage", "request_sha256", "choice") if k in s} for s in result["stages"]],
                              status=result["status"], taint_receipt=receipt, same_root=key in same, other_root=key in other))
        roots[gt] = dict(project=spec["project"], candidate_in_284=spec["candidate_in_284"], hit=bool(same),
                         development=list(spec["development"]), basis=row["basis"], reference=refs, candidates=paths)
    summary = {}
    for label, group in (("all", list(roots.values())), ("new_candidate", [r for r in roots.values() if not r["candidate_in_284"]]),
                         ("already_candidate", [r for r in roots.values() if r["candidate_in_284"]])):
        summary[label] = dict(roots=len(group), same_root=sum(r["hit"] for r in group))
    result = dict(summary=summary, requests={s: {t: counts[(s, t)] for t in ("new", "reused")} for s in routes}, roots=roots)
    report = ["# 23 个 GT 的逐项终审", "",
              "“已有”指实验 284 至少有一个原命中 Detector 为该入口生成静态候选。点击入口可见 Scanner 的最终裁决，点击“回执”可核对模型原始回答。最后一列链接到登记的具体 finding。", "",
              "| GT | 项目 | 284 候选 | 开发阶段 Detector | 当前候选、入口与裁决 | 同根因 | 核对依据 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for gt, row in roots.items():
        label = "#" + gt if gt.isdigit() else gt.split("/")[-1]
        results = []
        for c in row["candidates"]:
            name = c["entry"].split("(")[0]
            st = STATUS[c["status"]]
            if c["other_root"]:
                st = "确认其他问题"
            link = f"[{c['detector']} {name} · {st}](outcomes/{c['packet']}.json)"
            if c["taint_receipt"]:
                link += f" · [回执]({c['taint_receipt']})"
            results.append(link)
        hrefs = "、".join(f"[{x['finding']}](../../{x['path']})" for x in row["reference"])
        columns = [label, row["project"], "已有" if row["candidate_in_284"] else "后来恢复", "、".join(row["development"]),
                   "<br>".join(results), "是" if row["hit"] else "否", row["basis"] + " " + hrefs]
        report.append("| " + " | ".join(columns) + " |")
    return result, ("\n".join(report) + "\n").encode(), archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true", help="由逐根因裁决重建派生表和校验值")
    args = parser.parse_args()
    result, table, archive = verify()
    pins = {name: digest((HERE / name).read_bytes()) for name in
            ("manifest.json", "adjudications.json", "review-results.json", "offline-probe.json")}
    verification = dict(sha256=pins, receipts=archive, summary=result["summary"], requests=result["requests"])
    if args.freeze:
        save(HERE / "scores.json", result)
        engine.atomic(HERE / "ROOTS.md", table)
        save(HERE / "verification.json", verification)
        save(HERE / "checkpoint.json", dict(stage="root_review_complete", **result["summary"], requests=result["requests"]))
    else:
        assert read(HERE / "scores.json") == result and (HERE / "ROOTS.md").read_bytes() == table
        assert read(HERE / "verification.json") == verification
    print(json.dumps(dict(roots=result["summary"], requests=result["requests"]), ensure_ascii=False))
