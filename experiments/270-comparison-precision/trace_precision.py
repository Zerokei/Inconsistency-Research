"""Rebuild or verify the two independent-finding TRACE projections offline."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ACTAINT_FINAL = (
    "experiments/11-actaint-buggy-batch/results/"
    "20261106-actaint-remaining26-final-human-resolution-v1"
)
PICKLE_REVIEW = (
    "datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/"
    "description/assets/original-evil-jar-readme.md"
)


def group(identity, disposition, keys, count, claim, reason, evidence=None):
    return dict(id=identity, disposition=disposition, keys=keys.split(), count=count,
                claim=claim, reason=reason, evidence=evidence)


COMMON = (
    group("pickle-converter-call", "fp", "82fc28ece0c0594616093c98", 1,
          "CurveProxyLogic.add_liquidity 的外部调用缺少权限控制。",
          "原复盘确认此转换器在 Controller 执行上下文中参与已登记的组合缺陷。冻结报警只指向转换器的局部调用，缺少该授权主体和对应效果。原复盘未确认该局部调用存在独立越权效果。",
          f"{PICKLE_REVIEW}#L56-L75"),
    group("multichain-transfer-permit", "pending", "d54309b98ba11bc37aba6989", 1,
          "AnyswapV4Router.anySwapOutUnderlyingWithTransferPermit 的底层转账缺少授权。",
          "冻结复核引用的原复盘未列此入口。本版本仅登记底层代币的签名接口，无法核实实际签名约束和转账授权。"),
    group("behodler-factory-configuration-close", "extra_confirmed", "8aa8ec7805fade5382d72a5a", 1,
          "任意调用者可关闭 ProposalFactory 实例的配置期。",
          "冻结复核确认同一审计版本的 Governable 缺陷。报警改写 ProposalFactory 的配置状态，目标 GT 覆盖 FlashGovernanceArbiter 的配置状态，作为不同对象的 GT 外确证计一次。"),
)

FOUR_O = (
    group("behodler-arbiter-enforcement", "fp", "2b29f834b2328d796d996add cc684322628c32f7ad2b3dc1", 2,
          "任意调用者可通过 FlashGovernanceArbiterLike.setEnforcement 改写全局 enforcement。",
          "同版两份展平文件含同一接口，补全均虚构全局写入。冻结复核指向同一实际实现，其写入以调用者为键。"),
    group("traitforge-airdrop-user-amount", "fp", "6fed1752d2a725a9d1f00668 207dd04a4121e34c4a111621", 4,
          "IAirdrop.addUserAmount 可由任意调用者改写用户的 Airdrop 记账。",
          "同版 EntropyGenerator 与 NukeFund 展平文件都抽取 IAirdrop 的同一声明。后一份输入又绑定三个案例。两次补全均丢失同一生产实现的 onlyOwner。"),
    group("vader-change-dao", "fp", "0a6109016c27420230d8ff58", 3,
          "任意调用者可通过 iVADER.changeDAO 改写 Vader 的 DAO 身份。",
          "三个案例共用同一 Pools.sol 哈希及候选。补全从接口虚构无权限写入，实际实现有 onlyDAO。"),
)

LUNA = (
    group("curves-feesplitter-set-curves", "fp", "c38194a5e824da1a38065c25 19e7d19d003d9d2ebf2fbc11", 2,
          "FeeSplitter.setCurves 无权限写入补全定义的单值枚举状态。",
          "同版两份展平文件抽取同一 setter，补全代码完全相同。该枚举写入未表达 H-04 的可信外部数据源替换，未报告独立越权效果。"),
    group("gondi-erc20-permit", "fp", "5e411df7812f509c2248ef49 53ad6aa8925c3caedc6c384c", 2,
          "抽象 ERC20.permit 可无所有者授权地改写 allowance。",
          "Gondi 同一审计版本的展平文件抽取同一抽象 ERC20 依赖，补全代码完全相同。报警未区分具体代币实例，实际操作保留所有者签名约束。"),
    group("maia-may-erc20-permit", "fp",
          "6311954fdb528fdfd41ac9cc ca2ebd66a0dba6b85c66ef39 eb7feafdc427b060694e5c98 e2245080c7ec9d2f9f004efc", 4,
          "抽象 ERC20.permit 可无所有者授权地改写 allowance。",
          "Maia 2023-05 同一审计版本的四份展平文件抽取同一抽象 ERC20 依赖，补全代码完全相同。报警未区分具体代币实例，实际操作保留所有者签名约束。2023-09 是另一次审计。"),
    group("spartan-dao-proposal-creation", "fp",
          "3be889a93f3a51de415030e4 403246dcc53970fdfcbb3fa1 5f9738c53043a2a3cc07ee4e 1bc32dda66a9a3b3b9d403dd", 4,
          "任意调用者能越权创建同一 Spartan DAO 的提案记录。",
          "四个入口面向同一提案账本，调用相同的 checkProposal 和 payFee。四份补全统一简化这些检查，实际报警均止于提案登记。源码的登记与后续治理执行各有约束。"),
    group("vader-dao-proposal-creation", "fp", "2b19bb9dd10a844e1bc683f7 eda28f86aac8bca18800d6ef", 6,
          "任意调用者能越权创建同一 Vader DAO 的提案记录。",
          "三个案例共享同一 Pools.sol 哈希。两个入口均为同一 DAO 增加 proposalCount 并登记待投参数。报警都止于提案登记，拨款和地址实际修改有后续治理检查。"),
    group("vader-sync-synth", "fp", "1681d913c04df2f297d2d753", 3,
          "Pools.syncSynth 的公开状态写入缺少权限控制。",
          "三个别名绑定同一候选。生产函数修改池自己的份额和供给量，补全增加的开放 synthByToken 写入不来自该生产函数。"),
    group("vader-unlock-units", "fp", "91dd76237f374313067e3e61", 3,
          "Pools.unlockUnits 的 LP 扣减缺少权限控制。",
          "三个别名绑定同一候选。被扣份额归调用者自己，冻结 H-14 的第三方扣减位于 lockUnits。"),
    group("vader-burn-synth-write", "fp", "546e136d20c137d5bbe88a74", 3,
          "Pools.burnSynth 的状态写入缺少权限控制。",
          "三个别名绑定同一候选。补全省略了原版按基础资产扣账的语义，冻结报警未指出付款资产身份缺口，孤立写入未发现独立越权依据。"),
    group("vader-borrow-for-member-write", "fp", "2dbd615ff6672cf3133a470a", 3,
          "Router.borrowForMember 的借款状态写入缺少权限控制。",
          "三个别名绑定同一候选。补全用受 ERC20 allowance 约束的 transferFrom 代替真实 LP 记账，报警未指出原版的成员同意缺口，也未证明补全所报写入可越权。"),
    group("vader-replace-anchor", "fp", "9df11f71d6fda7dc78188948", 3,
          "Router.replaceAnchor 可由无权限调用者替换锚点清单。",
          "三个别名绑定同一候选。替换受锚点身份、深度和价格条件约束。TRACE 没有指出对这些准入约束的破坏，原 M-11 确认的是同一清单的重复追加。同主张的 ACTaint F-11 已结案为 FP。",
          f"{ACTAINT_FINAL}/fp.json#vader-m11/F-11"),
    group("vader-vether-fee-exemption", "out_of_scope", "4ee565ece0baa0e9632a029a", 3,
          "Vether.addExcluded 可由任意调用者设置手续费豁免。",
          "三个别名绑定同一候选和同一源码哈希。最终冻结来源裁决确认该片段为简化测试的 Vether 替身，与生产部署不同，单列为范围外。",
          f"{ACTAINT_FINAL}/scope-exclusions.json#VADER-VETHER-FIXTURE"),
)


def read_json(path):
    content = path.read_bytes()
    return json.loads(gzip.decompress(content) if path.suffix == ".gz" else content)


def relative(path):
    return path.relative_to(ROOT).as_posix()


def digest(text):
    return sha256(text.encode()).hexdigest()


def warning_bindings(arm, manifest, wanted):
    bindings = {}
    source_records = {}
    static_records = {}
    for case in manifest["cases"]:
        if case["case"] not in wanted:
            continue
        for binding in case["files"]:
            identity = binding["id"]
            path = arm / "files" / f"{identity}.json.gz"
            if identity not in source_records:
                source_records[identity] = read_json(path)
            source = source_records[identity]
            for candidate in source["candidates"]:
                material = [source["name"], candidate["name"], candidate["snippet"]]
                key = digest(json.dumps(material, ensure_ascii=False))[:24]
                if key not in wanted[case["case"]]:
                    continue
                if key not in static_records:
                    static_path = arm / "static" / f"{key}.json.gz"
                    generated_path = arm / "generated" / f"{key}.json.gz"
                    static = read_json(static_path)
                    assert static["status"] == "decision" and static["result"] != "Secure", key
                    static_records[key] = dict(
                        native_warning=static["result"], static=relative(static_path),
                        generated=relative(generated_path),
                        generated_code_sha256=digest(read_json(generated_path)["code"]),
                    )
                expected_hash = manifest["sources"][identity]["sha256"]
                assert sha256((ROOT / binding["path"]).read_bytes()).hexdigest() == expected_hash, binding
                pair = (case["case"], key)
                assert pair not in bindings, pair
                bindings[pair] = dict(
                    source=binding["path"], source_sha256=expected_hash, identification=relative(path),
                    function=candidate["name"], start_line=candidate["start"], end_line=candidate["end"],
                    source_snippet_sha256=digest(candidate["snippet"]), **static_records[key],
                )
    return bindings


def assign_groups(adjudications, rows, cases, bindings):
    overrides = {}
    memberships = {}
    identical_completions = {
        "behodler-arbiter-enforcement", "curves-feesplitter-set-curves",
        "gondi-erc20-permit", "maia-may-erc20-permit",
    }
    for item in adjudications:
        pairs = [pair for pair in rows if pair[1] in item["keys"]]
        assert len(pairs) == item["count"] and all(pair not in overrides for pair in pairs), item["id"]
        identities = {(cases[case]["project"], cases[case]["audit"]) for case, _ in pairs}
        assert len(identities) == 1, (item["id"], identities)
        project, version = identities.pop()
        sources = [rows[pair][1] for pair in pairs]
        if item["evidence"]:
            sources.append(item["evidence"])
        memberships[item["id"]] = dict(
            id=item["id"], project=project, version=version, claim=item["claim"], reason=item["reason"],
            members=["/".join(pair) for pair in pairs], disposition=item["disposition"], evidence=sources,
        )
        overrides.update(dict.fromkeys(pairs, item["id"]))
        if item["id"] in identical_completions:
            for field in ("source_snippet_sha256", "generated_code_sha256", "native_warning"):
                assert len({bindings[pair][field] for pair in pairs}) == 1, (item["id"], field)
        if item["id"] == "traitforge-airdrop-user-amount":
            assert len({bindings[pair]["source_snippet_sha256"] for pair in pairs}) == 1
    return overrides, memberships


def build(experiment, arm_name, adjudications):
    arm = experiment / arm_name if arm_name else experiment
    manifest_path = experiment / "manifest.json"
    results_path = experiment / "results.json"
    manifest = read_json(manifest_path)
    results = read_json(results_path)
    snapshot_path = ROOT / manifest["snapshot"]
    snapshot = gzip.decompress(snapshot_path.read_bytes())
    assert sha256(snapshot).hexdigest() == manifest["registry_sha256"]
    registry = json.loads(snapshot)
    cases = {case["case_id"]: case for case in registry["cases"]}
    findings = {(case["case"], row["id"]): row for case in results["cases"] for row in case["findings"]}
    rows = {}
    review_paths = sorted((experiment / "review").glob("*.json"))
    wanted = defaultdict(set)
    for path in review_paths:
        for index, review in enumerate(read_json(path)):
            case, key = review["case"], review["key"]
            pair = (case, key)
            assert pair not in rows, pair
            rows[pair] = (review, f"{relative(path)}#/{index}")
            wanted[case].add(key)
    assert len(rows) == results["case_warning_count"]
    assert Counter(review["classification"] for review, _ in rows.values()) == results["alarm_classes"]
    bindings = warning_bindings(arm, manifest, wanted)
    assert set(bindings) == set(rows), set(rows) - set(bindings)
    overrides, memberships = assign_groups(adjudications, rows, cases, bindings)

    alarms = []
    for pair, (review, locator) in rows.items():
        case, key = pair
        member = "/".join(pair)
        frozen_class = review["classification"]
        evidence = dict(review=locator, frozen_reason=review["reason"], **bindings[pair])
        record = dict(member=member, project=cases[case]["project"], version=cases[case]["audit"],
                      frozen_classification=frozen_class, entry_findings=review["entry_findings"],
                      root_findings=review["root_findings"], evidence=evidence)
        if frozen_class == "gt":
            assert pair not in overrides
            targets = []
            for finding in review["root_findings"]:
                target = findings[(case, finding)]
                assert key in target["evidence"]
                targets.append(dict(case_finding=f"{case}/{finding}", root=target["root"]))
            record.update(disposition="gt", targets=targets, reason="沿用冻结根因命中。")
        elif key == "65fa9e27d4753add17108f2c" and frozen_class == "extra_confirmed":
            target = findings[("vader-h14", "H-14")]
            assert key in target["evidence"]
            assert bindings[pair]["source_sha256"] == bindings[("vader-h14", key)]["source_sha256"]
            record.update(disposition="gt", targets=[dict(case_finding="vader-h14/H-14", root=target["root"])],
                          reason="同一 Pools.sol、同一候选及同一 LP 扣减主张，归入本组已命中的 H-14。")
        elif pair in overrides:
            target = memberships[overrides[pair]]
            record.update(disposition=target["disposition"], group=target["id"], reason=target["reason"])
        else:
            assert frozen_class == "fp", (pair, frozen_class)
            group_id = f"fp/{member}"
            claim = f"{evidence['function']} · {evidence['native_warning']}"
            memberships[group_id] = dict(
                id=group_id, project=record["project"], version=record["version"], claim=claim,
                reason=review["reason"], members=[member], disposition="fp", evidence=[locator],
            )
            record.update(disposition="fp", group=group_id, reason=review["reason"])
        alarms.append(record)

    observed = {root["root"] for root in results["roots"] if root["hit"]}
    projected_hits = {target["root"] for row in alarms for target in row.get("targets", [])}
    assert observed == projected_hits
    target_roots = {root["root"] for root in results["roots"]}
    assert target_roots == {finding["root"] for finding in findings.values()}
    groups = sorted(memberships.values(), key=lambda item: item["id"])
    dispositions = defaultdict(list)
    for item in groups:
        dispositions[item["disposition"]].append(item)
    projected_members = Counter(member for item in groups for member in item["members"])
    assert projected_members == Counter(row["member"] for row in alarms if row["disposition"] != "gt")

    fp_groups = dispositions["fp"]
    pending = dispositions["pending"]
    extras = dispositions["extra_confirmed"]
    exclusions = dispositions["out_of_scope"]
    denominator = len(observed) + len(fp_groups)
    input_files = [manifest_path, results_path, snapshot_path, *review_paths, ROOT / PICKLE_REVIEW]
    if arm_name is None:
        input_files.extend(ROOT / ACTAINT_FINAL / name for name in ("fp.json", "scope-exclusions.json"))
    metrics = dict(
        case_alarms=len(alarms), frozen_class_counts=results["alarm_classes"], gt_roots=len(target_roots),
        tp_gt=len(observed), fp_unique=len(fp_groups), pending_unique=len(pending),
        extra_confirmed_unique=len(extras), out_of_scope_unique=len(exclusions),
        fp_alarm_records=sum(len(item["members"]) for item in fp_groups),
        precision_provisional=len(observed) / denominator,
        precision_if_all_pending_fp=len(observed) / (denominator + len(pending)),
        gt_roots_unhit=len(target_roots - observed),
        gt_roots_unhit_no_complete_case=sum(not row["hit"] and not row["any_complete_case"]
                                            for row in results["roots"]),
    )
    return dict(
        schema_version=1, source_experiment=manifest["experiment"], model=manifest["model"],
        registry_version=registry["registry_version"], registry_sha256=manifest["registry_sha256"],
        inputs=[relative(path) for path in input_files],
        input_sha256={relative(path): sha256(path.read_bytes()).hexdigest() for path in input_files},
        metrics=metrics, groups=fp_groups, pending=pending, extra_confirmed=extras,
        out_of_scope=exclusions, alarms=alarms,
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate the two TRACE projection files.")
    options = parser.parse_args()
    configs = (
        ("268-trace-repo-corpus", "gpt-4o", "trace-4o.json", COMMON + FOUR_O),
        ("269-trace-luna-json", None, "trace-luna-json.json", COMMON + LUNA),
    )
    for experiment, arm, filename, adjudications in configs:
        data = build(HERE.parent / experiment, arm, adjudications)
        expected = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        output = HERE / filename
        if options.write:
            output.write_text(expected, encoding="utf-8")
        else:
            assert output.read_text(encoding="utf-8") == expected, f"{filename} does not match the frozen projections."
        print(filename, json.dumps(data["metrics"], ensure_ascii=False))


if __name__ == "__main__":
    main()
