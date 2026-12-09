"""Materialize the formal r405 compilation closures and verified external consumers."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
from posixpath import normpath
import re
import subprocess

from pack import HERE, ROOT, digest, emit, frozen_rows, target_names, write_json

READINESS = HERE.parent / "281-scanner-source-readiness"
FORMAL = HERE / "formal"
LAYER = "test_cases"
GYM = "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report"
ALP = "dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report"
OPEN = "dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report"
PICKLE = "dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report"
TIME = "dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report"
BABY = "dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report"
P404 = "dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report"

# Flattened registered files can contain inherited contracts and unrelated packages.
# Only the standalone registered production scopes below are eligible as targets.
FLATTENED_TARGETS = {
    GYM: ("GymSinglePool",),
    ALP: ("StableCoinVault", "ApolloXBscVault"),
    OPEN: ("RewardVaultDelegator",),
    PICKLE: ("ControllerV4",),
    TIME: ("Forwarder",),
    BABY: ("BabySmartRouter",),
    P404: ("P404Token",),
}
CONTEXT_ONLY = {
    (ALP, "AggregationRouterV5.sol"),
    (TIME, "ERC20BurnableUpgradeable.sol"),
    (TIME, "ERC20Upgradeable.sol"),
    (TIME, "MulticallUpgradeable.sol"),
    (TIME, "ERC2771ContextUpgradeable.sol"),
    ("centrifuge-m4", "IERC4626.sol"),
    ("wildcat-h3", "IWildcatMarketControllerEventsAndErrors.sol"),
}
STANDALONE_TARGETS = {
    ("mimo-m6", "MIMOProxyFactory.sol"): ("MIMOProxy", "MIMOProxyFactory"),
    ("wildcat-h3", "WildcatMarketConfig.sol"): ("WildcatMarketConfig", "WildcatMarket"),
}
# Exact pragma or irreconcilable source versions require a separate build unit.
PARTITIONS = {
    (ALP, "AggregationRouterV5.sol"): (
        "router-context", "1inch 0.8.17 与 ALP 0.8.20 的准确 pragma 不相容；第三方调用上下文。"
    ),
    (TIME, "MainContractFlattened.sol"): (
        "forwarder", "转发器锁定 0.8.0，被调 TokenERC20 输入需要 0.8.11 以上。"
    ),
    ("pooltogether-prize-m6", "PrizePool.sol"): (
        "registered-flat", "登记展平文件要求 ^0.8.24，锁定审计版 PrizePool 要求 0.8.17。"
    ),
}
# Unlock's historical isolated build used 0.8.2. The minimum version
# compatible with both registered entries retains the project together.
COMPATIBLE_PROJECT_VERSION = {"unlock-m8": "0.8.4"}


def decode(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def frozen(filename):
    path = READINESS / filename
    expected = decode(READINESS / "manifest.json")["outputs_sha256"][filename]
    if digest(path.read_bytes()) != expected:
        raise ValueError(f"281 证据文件已变更 {filename}")
    return decode(path)


def checked_bytes(path, expected):
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"源文件已变更 {path}")
    return raw


def passed_attempt(row):
    return next(a for a in (row.get("baseline"), *row["attempts"])
                if a and a.get("compile", a)["status"] == "typed_ast_verified")


def source_input(file, row):
    attempt = passed_attempt(row)
    expected = attempt.get("compile", attempt)
    entry = attempt.get("entrypoint", file["unit"])
    proof = {
        "registered_source": file["path"],
        "recorded_compiler": expected["version"],
        "recorded_entrypoint": entry,
    }
    if "archive" in attempt:
        archive = ROOT / attempt["archive"]
        checked_bytes(archive, attempt["archive_sha256"])
        doc = decode(archive)
        for key in attempt["json_path"]:
            doc = doc[key]
        sources = {path: item["content"].encode() for path, item in doc["sources"].items()}
        settings = doc.get("settings") or {"remappings": doc.get("remappings", [])}
        proof.update(archive=attempt["archive"], archive_sha256=attempt["archive_sha256"],
                     json_path=attempt["json_path"])
    elif "files" in attempt:
        sources = {}
        for item in attempt["files"]:
            provider = item.get("provider") or str(Path(attempt["source_dir"]) / item["path"])
            sources[item["path"]] = checked_bytes(ROOT / provider, item["sha256"])
        settings = {**attempt.get("compiler_settings", {}), "remappings": attempt.get("remappings", [])}
        proof.update(source_dir=attempt["source_dir"])
        for key in ("context_manifest", "provider_provenance"):
            if key in attempt:
                proof[key] = attempt[key]
    else:
        sources = {entry: checked_bytes(ROOT / file["path"], file["sha256"])}
        settings = {}
    expected_files = {item["path"]: item["sha256"] for item in attempt.get("files", [])}
    observed = {name: digest(raw) for name, raw in sources.items()}
    if len(sources) != expected["input_unit_count"] or observed[entry] != file["sha256"]:
        raise ValueError(f"281 输入记录不匹配 {file['path']}")
    if any(observed[name] != sha for name, sha in expected_files.items()):
        raise ValueError(f"281 输入单元哈希不匹配 {file['path']}")
    if entry.startswith("/"):
        # The verified RewardVault input uses absolute source names and only relative
        # project imports. Scanner materializes these same bytes at relative paths.
        normalized = {normpath(name.lstrip("/")): raw for name, raw in sources.items()}
        if len(normalized) != len(sources):
            raise ValueError(f"Normalized source collision {file['path']}")
        extra_remapping = "@openzeppelin/contracts//=@openzeppelin/contracts/"
        settings = {**settings, "remappings": [*settings.get("remappings", []), extra_remapping]}
        proof["unit_mapping"] = {
            name: normpath(name.lstrip("/")) for name in sources if normpath(name.lstrip("/")) != name
        }
        sources = normalized
        entry = normpath(entry.lstrip("/"))
    return entry, sources, settings, proof


def union_sources(left, right, case_id):
    for name, raw in right.items():
        if name in left and left[name] != raw:
            raise ValueError(f"Conflicting bytes in {case_id}: {name}")
        left[name] = raw


def select_contracts(case_id, file):
    basename = Path(file).name
    if (case_id, basename) in CONTEXT_ONLY:
        return ()
    if basename == "MainContractFlattened.sol":
        return FLATTENED_TARGETS[case_id]
    return STANDALONE_TARGETS.get((case_id, basename))


def repo_path(path):
    return path.relative_to(ROOT).as_posix()


def archived_sources(doc):
    return {name: unit["content"].encode() for name, unit in doc["stdJsonInput"]["sources"].items()}


def baby_context():
    evidence = HERE.parent / "98-babyswap-mining-evidence" / "provenance"
    path = evidence / "sourcify.json.gz"
    binding_path = evidence / "binding.json"
    binding = decode(binding_path)
    doc = decode(path)
    inputs = archived_sources(doc)
    for name, old in (("contracts/farm/SwapMining.sol", "SwapMining.sol"),
                      ("contracts/libraries/BabyLibrary.sol", "BabyLibrary.sol")):
        if inputs[name] != (evidence / old).read_bytes():
            raise ValueError(f"BabySwap 源码与历史绑定不匹配 {name}")
    runtime = bytes.fromhex(doc["runtimeBytecode"]["onchainBytecode"][2:])
    if (doc["address"].lower() != binding["consumer"]
            or runtime != bytes.fromhex(doc["runtimeBytecode"]["recompiledBytecode"][2:])
            or digest(runtime) != binding["runtime_sha256"]):
        raise ValueError("BabySwap 的已验证运行时代码不匹配")
    context = {
        "category": "historical_runtime_binding",
        "root": "contracts/farm/SwapMining.sol",
        "imported_by_registered_target": False,
        "source_archive": repo_path(path),
        "source_archive_sha256": digest(path.read_bytes()),
        "binding": {"from_contract": "BabyBaseRouter", "from_field": "swapMining",
                    "from_address": binding["router"], "to_contract": "SwapMining",
                    "to_address": binding["consumer"], "network": binding["network"],
                    "storage_block": binding["historical_block"], "storage_slot": binding["storage_slot"],
                    "source": repo_path(binding_path), "sha256": digest(binding_path.read_bytes())},
    }
    return inputs, doc["stdJsonInput"]["settings"], context


TOKENS = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[a-zA-Z0-9_$]+|[^\s]""")


def contract_tokens(raw, declaration):
    code = raw.decode()
    tokens = TOKENS.findall(code[code.index(declaration):])
    return [token for token in tokens if not token.startswith(("//", "/*"))]


def check_runtime_match(doc):
    match = doc["runtimeBytecode"]
    onchain = bytes.fromhex(match["onchainBytecode"][2:])
    rebuilt = bytes.fromhex(match["recompiledBytecode"][2:])
    rules = match["transformations"]
    if len(rules) != 1 or rules[0]["type"] != "replace" or rules[0]["reason"] != "cborAuxdata":
        raise ValueError("P404 的运行时代码差异需要复核")
    metadata_offset = rules[0]["offset"]
    for raw in (onchain, rebuilt):
        if len(raw) - int.from_bytes(raw[-2:], "big") - 2 != metadata_offset:
            raise ValueError("P404 编译元数据边界不匹配")
    if onchain[:metadata_offset] != rebuilt[:metadata_offset]:
        raise ValueError("P404 链上与重编译执行字节码不匹配")
    return digest(onchain)


def p404_context():
    wrapper_path = FORMAL / "p404-wrapper-sourcify.json.gz"
    nft_path = FORMAL / "p404-nft-sourcify.json.gz"
    wrapper, nft = decode(wrapper_path), decode(nft_path)
    for doc in (wrapper, nft):
        if doc["chainId"] != "56" or doc["creationMatch"] != "match" or doc["runtimeMatch"] != "match":
            raise ValueError("P404 Sourcify 验证记录不匹配")
    creation = wrapper["creationBytecode"]
    args = bytes.fromhex(creation["transformationValues"]["constructorArguments"][2:])
    if not bytes.fromhex(creation["onchainBytecode"][2:]).endswith(args):
        raise ValueError("P404 构造参数与链上创建代码不匹配")
    constructor = next(entry["inputs"] for entry in wrapper["abi"] if entry["type"] == "constructor")
    nft_argument = next(i for i, arg in enumerate(constructor)
                        if arg["name"] == "_erc721" and arg["type"] == "address")
    word = args[32 * nft_argument:32 * (nft_argument + 1)]
    if len(word) != 32 or any(word[:12]):
        raise ValueError("P404 构造参数的 ABI 地址编码不匹配")
    nft_address = "0x" + word[12:].hex()
    if nft_address != nft["address"].lower() or wrapper["address"].lower() not in P404:
        raise ValueError("P404 构造参数指向的 NFT 地址不匹配")
    wrapper_src = archived_sources(wrapper)["token.sol"]
    registered = ROOT / f"datasets/test_cases/{P404}/buggy/MainContractFlattened.sol"
    declaration = "contract P404Token "
    if contract_tokens(wrapper_src, declaration) != contract_tokens(registered.read_bytes(), declaration):
        raise ValueError("P404 包装合约的登记展平实现与已验证项目文件不匹配")
    context = {
        "category": "verified_deployment_constructor_binding",
        "root": "nft.sol",
        "imported_by_registered_target": False,
        "binding": {"from_contract": "P404Token", "from_field": "erc721",
                    "from_address": wrapper["address"], "to_contract": "P404NFT",
                    "to_address": nft["address"], "network": 56,
                    "constructor_argument_index": nft_argument,
                    "from_deployment": wrapper["deployment"], "to_deployment": nft["deployment"]},
        "sources": [
            {"path": repo_path(path), "sha256": digest(path.read_bytes()),
             "onchain_runtime_sha256": check_runtime_match(doc),
             "url": f"https://sourcify.dev/server/v2/contract/56/{doc['address']}?fields=all"}
            for path, doc in ((wrapper_path, wrapper), (nft_path, nft))
        ],
    }
    return archived_sources(nft), nft["stdJsonInput"]["settings"], context


def partition_context(case_id):
    base = ROOT / f"datasets/test_cases/{case_id}/description/assets"
    if case_id == TIME:
        path = base / "callee-deployment.json"
        chain = decode(path)
        deployment = chain["proxy_deployed_log"]
        forwarder = next(address for address in chain["initialization"]["trusted_forwarders"]
                         if address in TIME)
        return {
            "type": "proxy_creation_configuration",
            "network": 1,
            "block": chain["block_number"],
            "proxy": deployment["proxy"],
            "implementation": deployment["implementation"],
            "trusted_forwarder": forwarder,
            "source": repo_path(path),
            "sha256": digest(path.read_bytes()),
        }
    if case_id == ALP:
        path = base / "router-sourcify.json"
        doc = decode(path)
        return {
            "type": "registered_external_router",
            "network": int(doc["chainId"]),
            "address": doc["address"],
            "contract": doc["compilation"]["name"],
            "source": repo_path(path),
            "sha256": digest(path.read_bytes()),
        }
    return {
        "type": "parallel_registered_source_versions",
        "relation": "两份 PrizePool 源码按各自登记版本保存与编译。",
    }


def build(cases, rows):
    plans = []
    for case in cases:
        case_id = case["case_id"]
        buckets = defaultdict(list)
        for file in case["sources"]:
            unit, inputs, settings, proof = source_input(file, rows[file["path"]])
            basename = Path(file["path"]).name
            partition = PARTITIONS.get((case_id, basename), ("project", ""))
            buckets[partition].append((file, unit, inputs, settings, proof))
        for (bundle_id, split_reason), entries in sorted(buckets.items()):
            data = {}
            options = {}
            remappings = {}
            targets = {}
            contracts = {}
            proofs = {}
            closure_versions = set()
            for file, unit, inputs, settings, proof in entries:
                union_sources(data, inputs, case_id)
                for name, value in settings.items():
                    if name == "remappings":
                        for rule in value:
                            # Empty Solidity remapping context is equivalent to the global rule.
                            rule = rule.removeprefix(":")
                            prefix, destination = rule.split("=", 1)
                            if prefix in remappings and remappings[prefix] != destination:
                                raise ValueError(f"Conflicting remapping in {case_id}: {rule}")
                            remappings[prefix] = destination
                    elif name in {"optimizer", "viaIR", "evmVersion", "libraries"}:
                        if name in options and options[name] != value:
                            raise ValueError(f"Conflicting compiler option in {case_id}: {name}")
                        options[name] = value
                targets[unit] = file["path"]
                chosen = select_contracts(case_id, file["path"])
                if chosen is not None:
                    contracts[unit] = chosen
                proofs[unit] = proof
                if len(inputs) > 1:
                    closure_versions.add(proof["recorded_compiler"])
            if len(closure_versions) > 1:
                raise ValueError(f"Conflicting recorded compilers in {case_id}: {closure_versions}")
            version = next(iter(closure_versions), entries[0][4]["recorded_compiler"])
            version = COMPATIBLE_PROJECT_VERSION.get(case_id, version)
            provenance = {
                "basis": "registry_405_and_experiment_281_exact_sources",
                "entrypoint_evidence": proofs,
                "scope": "same_case_registered_sources_with_verified_dependencies",
            }
            if len(buckets) > 1:
                provenance["case_partitions"] = {
                    name: reason for name, reason in buckets if reason
                }
                provenance["sibling_bundle_ids"] = sorted(name for name, _ in buckets if name != bundle_id)
                provenance["case_partition_context"] = partition_context(case_id)
            if case_id in COMPATIBLE_PROJECT_VERSION:
                provenance["compiler_selection"] = "使用可同时编译同案登记入口的 0.8.4。"
            if case_id in {BABY, P404}:
                extra, extra_settings, context = baby_context() if case_id == BABY else p404_context()
                union_sources(data, extra, case_id)
                options.update({k: extra_settings[k] for k in ("optimizer", "evmVersion", "libraries")
                                if k in extra_settings})
                provenance["analysis_context"] = context
            plans.append({"case_id": case_id, "bundle_id": bundle_id, "sources": data, "targets": targets,
                          "provenance": provenance, "remappings": [f"{k}={v}" for k, v in remappings.items()],
                          "settings": options, "compiler": version, "contracts": contracts})
    return plans


def validate(plans):
    scope = frozen_rows()
    requests = []
    for plan in plans:
        case = plan["case_id"]
        registry = scope[LAYER, case]
        units = []
        for unit, raw in plan["sources"].items():
            selected = None
            sections = []
            if unit in plan["targets"]:
                target = plan["targets"][unit]
                selected, sections, reason = target_names(
                    unit, target, raw, registry[target], plan["contracts"].get(unit))
                if reason not in {"registered_filename", "single_registered_declaration", "explicit_declarations",
                                   "dependency_only", "registered_auxiliary"}:
                    raise ValueError(f"Scope requires review: {case} {unit} ({reason})")
            units.append({"unit": unit, "path": unit, "text": raw.decode(), "sha256": digest(raw),
                          "role": "production" if selected else "dependency", "contracts": selected or None,
                          "target_scope": {"dependency_only_sections": sections}})
        requests.append({"case_id": case, "bundle_id": plan["bundle_id"], "units": units,
                         "compiler": plan["compiler"],
                         "settings": {**plan["settings"], "remappings": plan["remappings"]}})
    output = subprocess.run(
        ["node", "--max-old-space-size=4000", str(FORMAL / "verify.cjs")],
        input=json.dumps(requests), text=True, capture_output=True, cwd=ROOT, check=True,
    )
    results = json.loads(output.stdout)
    if errors := [r for r in results if r.get("errors")]:
        raise ValueError(json.dumps(errors, indent=2, ensure_ascii=False))
    return results


def main():
    inventory = frozen("cases.json")
    evidence = frozen("formal-evidence.json.gz")
    rows = {row["registered_source"]: row for row in evidence["rows"]}
    recovered_ids = {row["case_id"] for row in rows.values()
                     if row["classification"] == "verified_recoverable_import_closure"}
    cases = [c for c in inventory["cases"] if c["layer"] == LAYER
             and c["case_id"] in recovered_ids | {BABY, P404}]
    plans = build(cases, rows)
    validations = validate(plans)
    for plan, validation in zip(plans, validations, strict=True):
        if (plan["case_id"], plan["bundle_id"]) != (validation["case_id"], validation["bundle_id"]):
            raise ValueError("Compilation receipt order changed")
        plan["compiler"] = validation["compiler"]
        outcome = emit(LAYER, **plan)
        validation["bundle"] = repo_path(outcome)
        validation["sha256"] = digest(outcome.read_bytes())
        validation["registered_source_count"] = len(plan["targets"])
    write_json(HERE / "formal-result.json", {
        "registry_version": inventory["registry_version"],
        "recovered_cases": sorted(recovered_ids),
        "analysis_context_cases": [BABY, P404],
        "registered_omissions": {
            c["case_id"]: c["omitted"] for c in cases if c["omitted"]
        },
        "bundles": validations,
        "unrecovered_contexts": decode(FORMAL / "unrecovered-contexts.json"),
    })


if __name__ == "__main__":
    main()
