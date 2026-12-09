"""核对 GT 补录台账与已登记的准入、身份修订事务。"""
import json
import re
from pathlib import Path


def validate(root: Path, manifest: dict, included: set[str]) -> list[str]:
    ledger = root / "misc/dataset-workbench/GT_ADDITIONS.md"
    if not ledger.is_file():
        return ["缺少 GT 补录台账：" + str(ledger)]
    extensions = {row["run"]: row for row in manifest.get("reference_extension_runs", [])}
    revisions = {row["run"] for row in manifest.get("reference_revision_runs", [])}
    expected = {}
    for event in manifest.get("evaluation_references", {}).get("revisions", []):
        cid, run = event["case_id"], event["run"]
        if cid not in included:
            continue
        if run in extensions:
            for fid in extensions[run]["added_finding_ids"]:
                expected[cid, fid] = run
        elif run in revisions:
            try:
                plan = json.loads((root / run / "plan.json").read_bytes())
            except (OSError, ValueError) as exc:
                return [f"无法核对 GT 身份修订 {run}：{exc}"]
            for mapping in plan["old_to_new_ids"]:
                original = expected.pop((cid, mapping["old_id"]), None)
                if original:
                    for fid in mapping["new_ids"]:
                        expected[cid, fid] = original

    seen = set()
    errors = []
    for line in ledger.read_text().splitlines():
        if not line.startswith("|") or line.startswith(("|---", "| 项目 |")):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 6:
            errors.append("补录台账列数错误：" + line)
            continue
        _, cid, fid, trigger, coverage, evidence = cells
        key = cid.strip("`"), fid.strip("`")
        if key in seen:
            errors.append(f"补录台账重复：{key}")
        seen.add(key)
        if trigger not in {"本系统报警", "ACTaint 报警", "资料复核补全", "触发来源待核"} or coverage not in {
            "原资料已有", "已查原资料未见", "待核对"
        }:
            errors.append(f"补录来源标签无效：{key}")
        links = [(ledger.parent / link).resolve() for link in re.findall(r"\]\(([^)]+)\)", evidence)]
        if any(not path.is_relative_to(root) or not path.is_file() for path in links):
            errors.append(f"补录证据链接无效：{key}")
        if key in expected and (root / expected[key] / "applied.json") not in links:
            errors.append(f"缺少本条 GT 的准入记录：{key}")
        if trigger.endswith("报警") and len(set(links)) < 2:
            errors.append(f"归因于检测器需要报警或复核记录：{key}")
    for key in sorted(expected.keys() - seen):
        errors.append(f"补录台账缺少：{key}")
    for key in sorted(seen - expected.keys()):
        errors.append(f"补录台账存在未登记或已失效的身份：{key}")
    return errors
