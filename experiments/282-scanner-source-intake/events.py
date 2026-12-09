"""Import the pending-review event builds from the frozen source-readiness inventory."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import posixpath
import re
import subprocess
from functools import cache
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
HISTORICAL = HERE.parent / "280-public-overgrant-expansion"
READINESS = HERE.parent / "281-scanner-source-readiness"
GAP_FILES = {
    "sir-vault-2025-03": "sir-sources.json",
    "unilend-v2-pool-2025-01": "unilend-sources.json",
}
REVIEW_FILES = {
    "abracadabra-cauldron-2025-10": "reviews/dhl-four-named-products-r388.json",
    "alkemi-earn-public-2026-03": "reviews/alkemi-historical-version-r399.json",
    "huma-v1-polygon-2026-05": "reviews/huma-historical-builds-r396.json",
    "secured-finance-2026-09-orderbook": "reviews/dhl-project-file-attribution-r293.json",
    "uncx-vesting-v2-2026-10": "reviews/dhl-late2026-retired-binding-r388.json",
}
SOURCE_TOKENS = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\bimport\b|;"""
)
SCANNER_SETTINGS = {"evmVersion", "libraries", "optimizer", "viaIR"}
TEST_DIRECTORY = {"mock", "mocks", "test", "tests", "poc", "pocs"}


def document(path):
    raw = path.read_bytes()
    return gzip.decompress(raw) if path.suffix == ".gz" else raw


def load(path):
    return json.loads(document(path))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@cache
def keccak(raw):
    return "0x" + subprocess.check_output(
        ["openssl", "dgst", "-keccak-256", "-binary"], input=raw,
    ).hex()


def git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def need(condition, message):
    if not condition:
        raise ValueError(message)


def metadata_of(archive):
    meta = archive["metadata"]
    return json.loads(meta) if isinstance(meta, str) else meta


class ExplorerSources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = {}

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        name = fields.get("data-cname", "")
        if name.endswith(".sol") and "data-csource" in fields:
            raw = fields["data-csource"].encode()
            need(name not in self.sources or self.sources[name] == raw, name)
            self.sources[name] = raw


def archived_sources(path, archive):
    if path.suffix == ".html":
        parser = ExplorerSources()
        # The archived explorer page stores line endings in an HTML attribute.
        parser.feed(path.read_text(encoding="utf-8"))
        return parser.sources
    for node in (archive.get("sources"), metadata_of(archive)["sources"] if "metadata" in archive else None):
        if node and all(isinstance(item.get("content"), str) for item in node.values()):
            return {name: item["content"].encode() for name, item in node.items()}
    raise ValueError(f"未找到完整源码映射 {path.name}")


def resolve_imports(source, raw, remappings):
    importing = False
    for match in SOURCE_TOKENS.finditer(raw.decode()):
        token = match.group()
        if token == "import":
            importing = True
        elif token == ";":
            importing = False
        elif importing and token[0] in "\"'":
            path = token[1:-1]
            if path.startswith("."):
                path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
            for rule in sorted(remappings, key=lambda r: len(r.split("=", 1)[0]), reverse=True):
                prefix, target = rule.split("=", 1)
                if path.startswith(prefix):
                    path = target + path[len(prefix):]
                    break
            yield path


def scanner_settings(original):
    settings = {name: value for name, value in original.items() if name in SCANNER_SETTINGS}
    # Metadata stores libraries as unit:Name, while Standard JSON takes nested objects.
    if settings.get("libraries"):
        settings["libraries"] = {}
        for key, address in original["libraries"].items():
            name, library = key.rsplit(":", 1)
            settings["libraries"].setdefault(name.lstrip("/"), {})[library] = address
    return settings


def bundle_paths(case_id, row, cache_root, downloads):
    if case_id in GAP_FILES:
        origin = row["historical_version"]
        raw_archive = downloads / GAP_FILES[case_id]
        saved_archive = HERE / "events" / (GAP_FILES[case_id]+".gz")
        yield raw_archive if raw_archive.exists() else saved_archive, HISTORICAL / origin["metadata_archive"]
        return
    pairs = row["source_map_verification"]
    frozen_catalog = {
        Path(key).name for key in pairs if not Path(key).is_absolute()
    }
    for name, verification in sorted(pairs.items()):
        metadata = Path(verification["metadata_match"])
        source = Path(name)
        if metadata.name in {"fusion-metadata.json", "delta-metadata.json"}:
            continue
        if source.is_absolute() and source.name in {"fusion-sources.json", "delta-sources.json"}:
            continue
        if source.is_absolute():
            source = cache_root / source.relative_to("/private/tmp")
        if metadata.is_absolute():
            metadata = cache_root / metadata.relative_to("/private/tmp")
        else:
            metadata = ROOT / metadata
        need(not frozen_catalog or metadata.name in frozen_catalog, metadata.name)
        yield source, metadata


def registered(case_id, row, descriptor):
    source_rows = {}
    records = {
        item["upstream_path"]: item for item in descriptor["records"]["assets"]
        if item["upstream_path"].endswith(".sol")
    }
    recorded_sources = {
        item["path"].removeprefix("../buggy/"): item["sha256"]
        for item in descriptor["sources"]
    }
    need(recorded_sources.keys() == records.keys(), case_id)
    for file in row["sources"]:
        rel = file["source_rel"]
        recorded = records[rel]
        repository_path = f"datasets/pending_review/{case_id}/buggy/{rel}"
        raw = (ROOT / repository_path).read_bytes()
        need(sha(raw) == file["sha256"] == recorded["sha256"] == recorded_sources[rel], repository_path)
        digest = recorded.get("compiler_source_keccak256")
        if digest:
            need(keccak(raw) == digest, str(repository_path))
        source_rows[rel] = {
            "path": repository_path,
            "sha256": file["sha256"],
            "registered_keccak256": digest,
        }
    need(source_rows.keys() == records.keys(), case_id)
    return source_rows


def read_bundle(source_path, metadata_path, registry, record):
    archive = {} if source_path.suffix == ".html" else load(source_path)
    frozen_bytes = document(metadata_path)
    frozen = json.loads(frozen_bytes)
    meta = metadata_of(frozen)
    original_settings = meta["settings"]
    compiler = meta["compiler"]["version"]
    target_path, contract = next(iter(original_settings["compilationTarget"].items()))
    need(len(original_settings["compilationTarget"]) == 1, metadata_path.name)
    body = archived_sources(source_path, archive)
    need(body.keys() == meta["sources"].keys(), f"{metadata_path.name}: 源文件路径集合有差异")
    if source_path != metadata_path and "metadata" in archive:
        need(metadata_of(archive) == meta, f"{metadata_path.name}: 两份元数据不一致")

    settings = scanner_settings(original_settings)
    remappings = [item.removeprefix(":") for item in original_settings.get("remappings", [])]
    normalized = {path.lstrip("/"): raw for path, raw in body.items()}
    need(len(normalized) == len(body), f"{metadata_path.name}: 路径规范化发生冲突")
    hashes = {}
    matching = {}
    for path, raw in sorted(body.items()):
        virtual = path.lstrip("/")
        need(not {"..", "."}.intersection(PurePosixPath(virtual).parts), path)
        digest = keccak(raw)
        need(digest == meta["sources"][path]["keccak256"].lower(), f"{metadata_path.name}: {path}")
        for dependency in resolve_imports(virtual, raw, remappings):
            need(dependency in normalized, f"{metadata_path.name}: {path} 缺依赖 {dependency}")
        hashes[virtual] = {"compiler_path": path, "keccak256": digest, "sha256": sha(raw)}
        if virtual in registry:
            registered_file = registry[virtual]
            matching[virtual] = "byte_exact" if registered_file["sha256"] == hashes[virtual]["sha256"] else "distinct_historical_bytes"
    virtual_target = target_path.lstrip("/")
    need(not TEST_DIRECTORY.intersection(part.lower() for part in PurePosixPath(virtual_target).parts), target_path)
    need(
        re.search(r"\bcontract\s+" + re.escape(contract) + r"\b", normalized[virtual_target].decode()) is not None,
        f"{metadata_path.name}: 编译目标缺失",
    )

    source_sha = sha(document(source_path))
    meta_sha = sha(frozen_bytes)
    primary = record.get("metadata_archive") and metadata_path.name == Path(record["metadata_archive"]).name
    if primary:
        need(meta_sha == record["metadata_sha256"], f"{metadata_path.name}: 与原登记元数据 SHA-256 不符")
        need(compiler == record["compiler_version"], f"{metadata_path.name}: 编译器版本改变")

    if "chainId" in frozen:
        identity = sourcify_identity(frozen, archive, record, primary)
        identifier = f"sourcify-{identity['chain_id']}-{identity['address'][2:]}"
        archive_url = "https://sourcify.dev/server/v2/contract/{chain_id}/{address}".format(**identity)
        source_url = (
            f"https://etherscan.io/address/{identity['address']}#code"
            if source_path.suffix == ".html" else archive_url + "?fields=sources"
        )
        if source_path.name.removesuffix(".gz") in GAP_FILES.values():
            source_url = archive_url + "?fields=matchId,compilation.name,metadata,sources,deployment"
        metadata_url = archive_url + "?fields=matchId,compilation.name,metadata,deployment"
        if primary:
            metadata_url = record["metadata_url"]
    else:
        identity, metadata_url = release_identity(frozen, record, frozen_bytes, compiler)
        source_url = metadata_url
        identifier = f"release-1.5.0-eth-{contract.lower()}"

    source_proof = {
        "compilation_target": {virtual_target: contract},
        "compiler": compiler,
        "historic_settings": original_settings,
        "metadata_sha256": meta_sha,
        "metadata_url": metadata_url,
        "source_archive_sha256": source_sha,
        "source_archive_url": source_url,
        **identity,
    }
    if metadata_path.is_relative_to(HISTORICAL):
        source_proof["frozen_metadata"] = metadata_path.relative_to(ROOT).as_posix()
    targets = {}
    contracts = {}
    if matching.get(virtual_target) == "byte_exact":
        targets[virtual_target] = registry[virtual_target]["path"]
        contracts[virtual_target] = [contract]
    evidence = {
        "bundle_id": identifier,
        "scope": "registered_deployment_target" if targets else "historical_compilation_context",
        "sources": hashes,
        "registered_file_comparison": matching,
        **source_proof,
    }
    return identifier, normalized, targets, contracts, evidence, settings, remappings, source_proof


def sourcify_identity(frozen, archive, record, primary):
    for key in ("chainId", "address", "matchId"):
        if key in archive:
            need(str(archive[key]).lower() == str(frozen[key]).lower(), f"来源档案 {key} 不一致")
    if primary:
        need(frozen["address"].lower() == record["implementation"].lower(), "登记实现地址改变")
        need(frozen["matchId"] == record["match_id"], "登记编译匹配 ID 改变")
        need(frozen["verifiedAt"] == record["verified_at"], "登记验证时间改变")
        if record.get("deployment_block"):
            need(
                int(frozen["deployment"]["blockNumber"]) == record["deployment_block"],
                "登记部署区块改变",
            )

    return {
        "kind": "sourcify_historical_match",
        "chain_id": str(frozen["chainId"]),
        "address": frozen["address"].lower(),
        "match_id": frozen["matchId"],
        "creation_match": frozen["creationMatch"],
        "runtime_match": frozen["runtimeMatch"],
        "verified_at": frozen["verifiedAt"],
        "deployment": frozen.get("deployment"),
    }


def release_identity(frozen, record, raw_archive, compiler):
    matches = [item for item in record["compiler_archives"] if item["sha256"] == sha(raw_archive)]
    need(len(matches) == 1, "官方发行版档案 SHA-256 与登记不符")
    match = matches[0]
    need(git_blob(raw_archive) == match["git_blob"] and compiler == match["compiler"],
         "官方发行版档案 Git blob 或编译器版本与登记不符")
    return {
        "kind": "official_historical_release_compilation",
        "chain_id": "1",
        "release_commit": record["release_commit"],
        "release_version": record["release_version"],
        "release_git_blob": match["git_blob"],
        "recorded_address": frozen["address"].lower(),
        "recorded_implementation": frozen.get("implementation"),
        "recorded_deployment_block": frozen["receipt"]["blockNumber"],
        "recorded_deployment_transaction": frozen["receipt"]["transactionHash"],
    }, match["url"]


def special_evidence(case_id, record, evidence, registry):
    if case_id == "sir-vault-2025-03":
        upstream = document(HISTORICAL / "catalog/sir-r402-project-vault.sol.gz")
        normalized = upstream.replace(b"\r\n", b"\n")
        target = registry["src/Vault.sol"]
        need(sha(normalized) == target["sha256"], "SIR 项目 Git 文件标准化后 SHA-256 不符")
        return {"project_source_url": record["source_url"], "git_file_sha256": sha(upstream),
                "registered_source_sha256": target["sha256"], "normalized_project_source": "CRLF_to_LF"}
    if case_id == "unilend-v2-pool-2025-01":
        return {"project_source_url": record["source_url"],
                "compiler_source_unit_names": "移除七个原始单元名开头的斜线，源码字节完整保留。"}
    if case_id == "alkemi-earn-public-2026-03":
        review = load(HISTORICAL / REVIEW_FILES[case_id])
        bodies = []
        for kind in ("git-file.sol", "compiler-input.sol"):
            source = review["archives"][kind]
            raw = document(HISTORICAL / source["path"])
            need(sha(raw) == source["sha256"], source["path"])
            raw = raw.replace(b"\r\n", b"\n")
            match = re.search(rb"(?m)^contract AlkemiEarnPublic\b", raw)
            need(match is not None, source["path"])
            bodies.append(b"\n".join(part.rstrip() for part in raw[match.start():].splitlines()).rstrip())
        need(bodies[0] == bodies[1] and sha(bodies[0]) == review["normalized_declaration_sha256"], case_id)
        return {"project_source_url": review["git_url"],
                "normalized_declaration_sha256": sha(bodies[0]),
                "normalized_project_source": "从唯一 AlkemiEarnPublic 主声明至文件末尾，比对时统一 CRLF 并忽略尾部空白。编译输入使用归档字节。"}
    if case_id == "huma-v1-polygon-2026-05":
        review = load(HISTORICAL / REVIEW_FILES[case_id])
        by_match = {build["match_id"]: build for build in evidence}
        for item in review["builds"]:
            build = by_match[item["match_id"]]
            need(build["metadata_sha256"] == item["metadata_sha256"], case_id)
            for asset in item["assets"]:
                actual = build["sources"][asset["upstream_path"]]
                need(actual["sha256"] == asset["sha256"], case_id)
                need(actual["keccak256"] == asset["compiler_source_keccak256"], case_id)
        return {"deployment_scope": "同一 Polygon 事件的两个独立历史实现。登记的主版本用作生产目标，第二版的同名源码与主版存在字节差异。"}
    if case_id == "metapool-2025-06-mpeth":
        blocks = {key: record[key] for key in (
            "version_recorded_at_block", "version_reaffirmed_at_block", "replaced_at_block",
        )}
        need(evidence[0]["deployment"]["blockNumber"] == "18851324", case_id)
        need(int(evidence[0]["deployment"]["blockNumber"]) < min(blocks.values()), case_id)
        return {"proxy_address": "0x48afbbd342f64ef8a9ab1c143719b63c2ad81710", **blocks}
    if case_id == "secured-finance-2026-09-orderbook":
        return {"deployment_scope": "三个 Ethereum 发行版构建；逐市场的事发代理、注册索引和实现映射缺独立历史配置。"}
    if case_id == "uncx-vesting-v2-2026-10":
        return {"deployment_scope": "Ethereum 和 Base 的登记生产文件同字节。BNB Chain 查无匹配档案；Robinhood Chain 的另一版本不属于 281 已对齐的登记生产源码。"}
    return {}


def run(args):
    inventory = READINESS / "pending-evidence.json.gz"
    hashes = load(READINESS / "manifest.json")["outputs_sha256"]
    need(sha(inventory.read_bytes()) == hashes[inventory.name], "冻结的事件来源清单哈希改变")
    rows = load(inventory)["rows"]
    results = {}
    for case_id, row in sorted(rows.items()):
        if not row["source_id"].startswith("dhl/"):
            continue
        descriptor = load(ROOT / f"datasets/pending_review/{case_id}/description/assets/source-records.json")
        record = descriptor["records"]["historical_version"]
        sources = registered(case_id, row, descriptor)
        bundles = [
            read_bundle(source, meta, sources, record)
            for source, meta in bundle_paths(case_id, row, args.cache_root, args.downloads)
        ]
        evidence = [bundle[4] for bundle in bundles]
        need(len(set(item["bundle_id"] for item in evidence)) == len(evidence), case_id)
        for rel in sources:
            need(any(item["registered_file_comparison"].get(rel) == "byte_exact" for item in evidence),
                 f"{case_id}: {rel} 缺完整历史编译来源")
        need(any(item["scope"] == "registered_deployment_target" for item in evidence),
             f"{case_id}: 缺登记范围内的部署目标")
        for identifier, raw, targets, contracts, data, settings, remappings, provenance in bundles:
            if not args.audit:
                from pack import emit

                path = emit("pending_review", case_id, identifier, sources=raw, targets=targets,
                            provenance=provenance, remappings=remappings, settings=settings,
                            compiler=data["compiler"], contracts=contracts)
                need(load(path)["config"]["contracts"] == contracts,
                     f"{case_id}/{identifier}: Scanner 目标白名单与核对结果不同")
                data["descriptor"] = path.resolve().relative_to(ROOT).as_posix()
        result = {
            "source_id": row["source_id"],
            "registered_sources": sources,
            "deployment_reference": record.get("history_url") or descriptor["records"].get("report"),
            "bundles": evidence,
            **special_evidence(case_id, record, evidence, sources),
        }
        if case_id in REVIEW_FILES:
            result["frozen_deployment_review"] = (HISTORICAL / REVIEW_FILES[case_id]).relative_to(ROOT).as_posix()
        results[case_id] = result
    need(len(results) == 23, "待复核事件数量改变")
    builds = [build for case in results.values() for build in case["bundles"]]
    return {
        "schema_version": 1,
        "registry_version": 405,
        "cases": results,
        "summary": {
            "cases": len(results),
            "registered_files": sum(len(case["registered_sources"]) for case in results.values()),
            "compiler_source_units": sum(len(build["sources"]) for build in builds),
            "compiler_builds": len(builds),
            "target_builds": sum(build["scope"] == "registered_deployment_target" for build in builds),
            "context_builds": sum(build["scope"] == "historical_compilation_context" for build in builds),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-root", type=Path, default=Path("/private/tmp"))
    parser.add_argument("--downloads", type=Path, default=Path("/private/tmp/scanner282-events"))
    parser.add_argument("--audit", action="store_true", help="verify the imports without writing Scanner packs")
    parser.add_argument("--output", type=Path, default=HERE / "events-result.json")
    args = parser.parse_args()
    result = run(args)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
