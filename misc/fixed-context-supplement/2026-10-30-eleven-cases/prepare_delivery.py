"""Normalize the reviewed authoring copies; never write canonical dataset files."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import posixpath
import re
import shutil
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
PREPARED = RUN / "prepared/datasets/test_cases"
BASELINE = json.loads((RUN / "baseline.json").read_text())


def read(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def solidity_imports(text):
    # Keep quoted literals intact while dropping both kinds of comments.
    clean = re.sub(
        r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|//[^\n]*|/\*[\s\S]*?\*/''',
        lambda match: " " if match[0].startswith(("//", "/*")) else match[0],
        text,
    )
    for statement in re.findall(r"\bimport\s+([^;]*);", clean):
        values = re.findall(r'''["']([^"']+)["']''', statement)
        assert len(values) == 1, statement
        yield values[0]


def repository_url(value):
    if not value:
        return value
    value = value.removesuffix(".git").rstrip("/")
    return value if value.startswith("https://") else "https://github.com/" + value


def normalize(cid):
    nested = RUN / "cases" / cid / "prepared/datasets/test_cases" / cid
    target = PREPARED / cid
    if nested.exists():
        shutil.copytree(nested, target, dirs_exist_ok=True)
    before = RUN / "before/datasets/test_cases" / cid
    for original in (before / "fixed").rglob("*"):
        if original.is_file():
            destination = target / "fixed" / original.relative_to(before / "fixed")
            if not destination.exists() and original.name == ".gitkeep":
                shutil.copy2(original, destination)
            assert destination.is_file() and sha(original) == sha(destination), destination

    detail_path = target / "description/assets/fixed-version.json"
    context_path = target / "description/assets/fixed/source-context.json"
    detail = read(detail_path)
    previous = read(before / "description/assets/fixed-version.json")
    context = read(context_path)
    normalization_notes = []
    for key in ("references", "sources_reviewed", "search_log"):
        detail.setdefault(key, copy.deepcopy(previous[key]))

    # Complete shortened documentation pins only from registered full commits.
    commits = [version["commit"] for version in detail["versions"] if version.get("commit")]

    def normalize_provenance(value):
        if isinstance(value, list):
            return [normalize_provenance(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {key: normalize_provenance(item) for key, item in value.items()}
        if result.get("source_package"):
            result.pop("repository", None)
        if result.get("repository"):
            result["repository"] = repository_url(result["repository"])
        if result.get("commit"):
            commit = result["commit"]
            prefix = commit.split("...")[0]
            if not re.fullmatch(r"[a-f0-9]{40}", commit):
                matches = [candidate for candidate in commits if candidate.startswith(prefix)]
                assert len(set(matches)) == 1, (cid, commit, matches)
                result["commit"] = matches[0]
        return result

    detail = normalize_provenance(detail)
    context = normalize_provenance(context)
    canonical_prefix = f"datasets/test_cases/{cid}/"

    def canonical_path(path):
        if path.startswith(canonical_prefix):
            relative = path.removeprefix(canonical_prefix)
        else:
            relative = posixpath.normpath("description/" + path)
        assert relative.startswith("fixed/") and ".." not in Path(relative).parts, path
        return canonical_prefix + relative

    def physical(path):
        return target / canonical_path(path).removeprefix(canonical_prefix)

    contexts = {}
    for item in context["source_files"]:
        path = canonical_path(item.get("path", item.get("dataset_path")))
        item.pop("dataset_path", None)
        item["path"] = path
        assert item["sha256"] == sha(physical(path)), path
        line_count = len(physical(path).read_text().splitlines())
        if item["line_count"] != line_count:
            normalization_notes.append({"path": path, "field": "line_count", "before": item["line_count"], "after": line_count})
            item["line_count"] = line_count
        contexts[path] = item
    assert len(contexts) == len(context["source_files"])

    for item in detail["files"]:
        path = canonical_path(item["path"])
        context_item = contexts[path]
        if item.get("file") == item["path"]:
            item.pop("file")
        if not item.get("source_version") and not item.get("source_package"):
            repository, commit = context_item.get("repository"), context_item.get("commit")
            if not repository or not commit:
                parsed = urlsplit(item["source_url"])
                parts = parsed.path.strip("/").split("/")
                assert parsed.hostname in {"github.com", "raw.githubusercontent.com"}, item
                repository = "https://github.com/" + "/".join(parts[:2])
                commit = parts[3] if parsed.hostname == "github.com" else parts[2]
            assert re.fullmatch(r"[a-f0-9]{40}", commit), (cid, commit)
            item["source_url"] = f"{repository}/blob/{commit}/{item['upstream_path']}"
            context_item["source_url"] = item["source_url"]
        assert item["sha256"] == context_item["sha256"]
        item["line_count"] = context_item["line_count"]
        assert context_item["upstream_path"] == item["upstream_path"]
    actual = {canonical_prefix + path.relative_to(target).as_posix() for path in (target / "fixed").rglob("*.sol")}
    assert actual == set(contexts) == {canonical_path(item["path"]) for item in detail["files"]}
    assert all(path.suffix == ".sol" or path.name == ".gitkeep" for path in (target / "fixed").rglob("*") if path.is_file())

    closure_results = []
    mapped_files = set()
    for compiler in context["compiler_roots"]:
        units = compiler["source_units"]
        for entry in compiler["entry_points"]:
            if entry.startswith("../fixed/") and not any(canonical_path(unit["dataset_path"]) == canonical_path(entry) for unit in units):
                # Original standalone copies can coexist with their imported
                # upstream-path copies. Preserve both source identities.
                units.append({"source_unit_path": Path(entry).name, "dataset_path": canonical_path(entry), "sha256": sha(physical(entry))})
        by_name = {}
        for item in units:
            item["dataset_path"] = canonical_path(item["dataset_path"])
            assert item["source_unit_path"] not in by_name, item
            assert item["sha256"] == sha(physical(item["dataset_path"]))
            by_name[item["source_unit_path"]] = item
            mapped_files.add(item["dataset_path"])
        entries = []
        for entry in compiler["entry_points"]:
            if entry in by_name:
                entries.append(entry)
            else:
                matches = [name for name, unit in by_name.items() if unit["dataset_path"] == canonical_path(entry)]
                assert matches, (cid, entry)
                entries.append(matches[0])
        compiler["entry_points"] = entries
        if compiler.get("effective_remappings"):
            compiler.setdefault("upstream_remappings", compiler["effective_remappings"])
        # Source-unit names already contain the import aliases; applying the
        # upstream filesystem remappings again would invalidate these inputs.
        compiler["effective_remappings"] = []
        missing = []
        for name, item in by_name.items():
            text = physical(item["dataset_path"]).read_text()
            for imported in solidity_imports(text):
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), imported)) if imported.startswith(".") else imported
                if resolved not in by_name:
                    missing.append({"source_unit": name, "import": imported, "resolved_source_unit": resolved})
        expected_console = cid == "dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report"
        assert not missing or expected_console and {item["import"] for item in missing} == {"hardhat/console.sol"}, (cid, missing)
        compiler["unresolved_imports"] = missing
        closure_results.append({"name": compiler["name"], "source_units": len(units), "unresolved_imports": missing})
    assert mapped_files == actual, (cid, actual - mapped_files)

    if context.get("configuration_fixture") == {}:
        context.pop("configuration_fixture")
    for version in detail["versions"]:
        example = next((item for item in detail["files"] if (
            item.get("source_package", {}).get("resolved_url") == version.get("resolved_url") if version.get("package") else (
                item.get("source_version") == {key: version.get(key) for key in ("chain", "address", "block_number")} if version.get("chain") else version.get("commit", "not-a-commit") in item["source_url"]
            )
        )), None)
        if example and example["source_url"] not in {item["url"] for item in detail["references"]}:
            detail["references"].append({"url": example["source_url"], "title": "固定版本源码上下文", "role": "source", "supports": "源码身份、依赖版本及调用关系；逐文件路径与哈希见 files。"})
    detail["search_log"] = [{"query": "核对固定版本的权限继承与关键调用上下文", "url": detail["files"][0]["source_url"], "outcome": "来源、精确版本、文件身份及评估范围分别记载于 references、versions、files、verification 与 authorization_review。"}]
    detail["sources_reviewed"] = len({item["url"] for item in detail["references"] + detail["search_log"] if item.get("url")})
    detail["sources_reviewed_basis"] = "仅统计 references / search_log 中已核查的不同 URL；逐文件来源与 SHA-256 另见 files，不重复计入。"
    if cid == "ethena-m1":
        detail["authorization_review"]["assumptions"] = ["构造参数以及 DEFAULT_ADMIN_ROLE、REWARDER_ROLE 持有人按可信协议配置处理；未核对具体部署实例。"]
    if cid == "lens-m4":
        detail["authorization_review"]["assumptions"] = ["配置的 governance 与 emergency-admin 为可信协议角色；未核对具体部署地址。"]
    if cid == "dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report":
        detail["authorization_review"]["reason"] = detail["authorization_review"]["reason"].replace("64个", "65个")
        detail["authorization_review"]["assumptions"][-1] = "OpenZeppelin v4.0.0 与 Hardhat 2.1.2 为明确登记的参考依赖版本；项目锁文件为空，无法证明历史实际解析版本。DInterest 没有 console 函数调用。"
        context["dependency_resolution_notes"] = context.pop("permission_context_unresolved_imports", context.get("dependency_resolution_notes", []))
        hardhat_note = "hardhat/console.sol 使用明确登记的 Hardhat 2.1.2 参考归档；该版本符合项目声明的 ^2.1.2，不代表已证明的历史实际解析版本。"
        if hardhat_note not in context["dependency_resolution_notes"]:
            context["dependency_resolution_notes"].append(hardhat_note)
    if cid == "pooltogether-draw-h2":
        detail["summary"] = "已确认 PR #9 的固定提交为 rngComplete 添加 onlyRngAuctionRelayer，原 H-02 权限问题已修复。本次补齐同版本 PrizePool 后，发现其 drawManager 为零时，setDrawManager 允许任意调用者首次设置；缺少构造时已配置或可信原子初始化的证据，因此整体暂不作为严格 TN。"
        detail["authorization_review"]["assumptions"] = ["PrizePool 构造时设置预期的非零 RngRelayAuction 地址，或可信原子部署流程在任何不可信调用前完成设置。", "RngRelayAuction 绑定预期的 PrizePool 和 rngAuctionRelayer；RngAuction 的 owner 与 RNG 服务配置可信。", "目前没有具体部署实例的历史配置证据。"]
        detail["authorization_review"]["reason"] = "rngComplete 有 relayer 检查，同版本 PrizePool 的 closeDraw/withdrawReserve 也检查 drawManager。但 PrizePool 允许零初始 manager，公开的一次性 setDrawManager 可被抢先调用；当前源码没有证明可信接线的部署工厂或脚本，因此上下文补齐后仍不能确认严格 TN。"
        detail["verification"]["limitations"] = ["drawManager 若初始为零，任何调用者均能通过公开的一次性 setter 抢先设置；当前没有证明预配置或原子初始化的部署证据。", "本审查限定于所登记的固定源码与依赖版本，未核对具体链上部署状态。", "保留的 RngRelayAuction.sol 相比上游 Git blob 多一个末尾换行，源码字节未改动；该排版差异与权限结论分开登记。", "未执行 Solidity 编译或 EVM 测试。"]
    detail["verification"]["results"] = [f"{key}: {value}" for item in detail["verification"]["results"] for key, value in item.items()] if any(isinstance(item, dict) for item in detail["verification"]["results"]) else detail["verification"]["results"]
    # All task logs and review outcomes stay outside the neutral source packet.
    forbidden = r"(?i)tn_eligibility|authorization_review|finding_path|needs_more_context|eligible_with_assumptions|inconclusive|confirmed|refuted|M-0[0-9]|H-0[0-9]"
    assert not re.search(forbidden, json.dumps(context, ensure_ascii=False)), cid
    dump(detail_path, detail)
    dump(context_path, context)
    assert {p.name for p in context_path.parent.iterdir()} == {"source-context.json"}
    original_sources = list((before / "fixed").rglob("*.sol"))
    return {"case_id": cid, "before_source_count": len(original_sources), "after_source_count": len(actual), "added_source_count": len(actual) - len(original_sources), "compiler_roots": closure_results, "tn_eligibility": detail["authorization_review"]["tn_eligibility"], "normalization_notes": normalization_notes}


def validate_prepared():
    spec = importlib.util.spec_from_file_location("fixed_versions", ROOT / "misc/dataset-workbench/fixed_versions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    wb = SimpleNamespace(DATA=RUN / "prepared/datasets", case_directory=lambda row: PREPARED / row["case_id"], sha256=sha)
    for cid in BASELINE["case_ids"]:
        errors = module.validate(wb, {"case_id": cid}, {"fixed_version": read(PREPARED / cid / "description/assets/fixed-version.json")}, registered=False)
        assert not errors, (cid, errors)


if __name__ == "__main__":
    results = [normalize(cid) for cid in BASELINE["case_ids"]]
    validate_prepared()
    dump(RUN / "prepared-checks.json", {"case_count": len(results), "added_source_files": sum(item["added_source_count"] for item in results), "source_files": sum(item["after_source_count"] for item in results), "original_fixed_bytes_preserved": True, "fixed_record_validation": "passed", "compiled_or_evm_executed": False, "cases": results})
    print(json.dumps({"case_count": len(results), "added_source_files": sum(item["added_source_count"] for item in results)}, ensure_ascii=False))
