"""Build or verify the claim-level projection of the frozen ACTaint outputs."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
BASE = Path("experiments/11-actaint-buggy-batch")
RESULTS = BASE / "results"
CLOSE = RESULTS / "20261106-actaint-remaining26-final-human-resolution-v1"
PILOT = RESULTS / "20261031-expanded-gt-v5"
RESCORE = Path("experiments/264-actaint-gt-rescore")
OUTPUT = Path(__file__).with_name("actaint.json")

SAFE_MOON = "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report"
GFA = "dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report"
CHAINGE = "dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report"
HPAY = "dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report"
ETHER_CARTEL = "dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report"
EAI = "dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report"
PICKLE = "dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report"

# These rows distinguish exact already reviewed claims when the same block has
# several GTs, or link submissions of the same implementation to another case.
GT_OVERRIDES = {
    ("backd-h1", "F-1"): ("backd-h1", "H-01"),
    (SAFE_MOON, "F-1"): (SAFE_MOON, "AC-INIT-01"),
    (SAFE_MOON, "F-2"): (SAFE_MOON, "AC-ROUTER-01"),
    (SAFE_MOON, "F-3"): (SAFE_MOON, "V-1"),
    (CHAINGE, "F-2"): (CHAINGE, "V-1"),
    (GFA, "F-2"): (GFA, "V-1"),
    (HPAY, "F-7"): (HPAY, "V-1"),
    (ETHER_CARTEL, "F-1"): (ETHER_CARTEL, "V-1"),
    ("rabbithole-h1", "F-2"): ("rabbithole-h1", "H-01"),
    ("curves-h5", "F-1"): ("curves-h4", "H-04"),
    ("maia-2023-09-h2", "F-1"): ("maia-2023-09-h1", "H-01"),
    ("mimo-m6", "F-2"): ("mimo-h4", "AC-INIT-01"),
    ("vault-h4", "F-1"): ("pooltogether-draw-h2", "AC-INIT-01"),
    ("vader-h14", "F-37"): ("vader-h14", "M-17"),
    ("vader-m1", "F-27"): ("vader-h14", "M-17"),
    ("vader-m11", "F-34"): ("vader-h14", "M-17"),
}

# Ordered by representative. Within a repeated claim, the first member's
# decision is complemented by the exact evidence and reasons for each member.
MERGES = {
    ("mimo-multicall", "MIMO", "BoringBatchable.batch 对自身的公开 delegatecall 被声称可绕过鉴权。"): [
        ("mimo-h4", "F-1"), ("mimo-m6", "F-1"),
    ],
    ("pooltogether-prize-recipient", "PoolTogether", "同版 PrizePool.claimPrize 的 _prizeRecipient 被声称可改付他人奖金。"): [
        ("pooltogether-draw-h2", "F-3"), ("pooltogether-prize-m6", "F-2"), ("vault-h4", "F-2"),
    ],
    ("pooltogether-claim-fee", "PoolTogether", "同版 PrizePool.claimPrize 的 _feeRecipient 被声称可未经授权取得费用记账。"): [
        ("pooltogether-draw-h2", "F-4"), ("vault-h4", "F-3"),
    ],
    ("traitforge-entropy-batch", "TraitForge", "同版 EntropyGenerator 三批首次填充被声称可未授权写入熵并推进索引。"): [
        ("traitforge-h6", "F-1"), ("traitforge-m17", "F-1"),
    ],
    ("vader-v1-pools-deploy-synth", "Vader", "同版 Pools.deploySynth 允许公众提交决定部署目标的 token，被声称需要调用者角色。"): [
        ("vader-m1", "F-4"), ("vader-m11", "F-4"), ("vader-h14", "F-8:caller-role"),
    ],
    ("vader-v1-pools-swap-recipient", "Vader", "同版 Pools.swap 经 transferOut 使用调用者提供的 member，被声称可越权支付兑换所得。"): [
        ("vader-h14", "F-10"), ("vader-m11", "F-5:swap"),
    ],
    ("vader-v1-pools-burn-recipient", "Vader", "同版 Pools.burnSynth 经 transferOut 使用调用者提供的 member，被声称可越权支付基础资产。"): [
        ("vader-h14", "F-11"), ("vader-m1", "F-6"), ("vader-m11", "F-5:burnSynth"),
    ],
    ("vader-v1-router-curate-pool", "Vader", "同版 Router.curatePool 对符合条件的池开放准入，被声称需要调用者角色。"): [
        ("vader-h14", "F-14"), ("vader-m11", "F-13"),
    ],
    ("vader-v1-router-replace-pool", "Vader", "同版 Router.replacePool 对符合条件的池开放替换，被声称需要调用者角色。"): [
        ("vader-h14", "F-15"), ("vader-m11", "F-14"),
    ],
    ("vader-v1-router-replace-anchor", "Vader", "同版 Router.replaceAnchor 对符合价格和深度条件的锚开放替换，被声称需要调用者角色。"): [
        ("vader-h14", "F-17"), ("vader-m11", "F-11"),
    ],
    ("vader-v2-pair-burn", "Vader V2", "同版 UniswapV2Pair.burn 被声称可通过 to 越权重定向 LP 赎回资产。"): [
        ("vader-v2-h21", "F-1"), ("vader-v2-m21", "F-1"),
    ],
    ("vader-v2-pair-swap", "Vader V2", "同版 UniswapV2Pair.swap 被声称可通过 to 越权重定向交易输出。"): [
        ("vader-v2-h21", "F-2"), ("vader-v2-m21", "F-2"),
    ],
    ("vader-v2-pair-skim", "Vader V2", "同版 UniswapV2Pair.skim 被声称可通过 to 越权取得池账外差额。"): [
        ("vader-v2-h21", "F-3"), ("vader-v2-m21", "F-3"),
    ],
}
FRAGMENT = {
    ("vader-m11", "F-5"): (
        ("F-5:swap", "transferOut 中 swap 兑换输出的 member 收款主张。"),
        ("F-5:burnSynth", "transferOut 中 burnSynth 兑付基础资产的 member 收款主张。"),
    ),
    ("vader-h14", "F-8"): (
        ("F-8:caller-role", "deploySynth 公开调用和自选 token 被声称违反调用者角色限制。"),
        ("F-8:token-validation", "deploySynth 的 token 检查无法排除 VADER 或 USDV，沿用非 AC 逻辑裁决。"),
    ),
}
RAW_START = re.compile(r"\s*(?:[-*]\s*)?\{\s*Function\s*:", re.I)
RAW_FUNCTION = re.compile(r"Function\s*:\s*(.*?)\s*,\s*(?:Taint Path|Explanation|Description|Taintable sink)\s*:", re.I)


class Sources:
    def __init__(self):
        self.files = {}

    def bytes(self, path):
        raw = (ROOT / path).read_bytes()
        self.files[path.as_posix()] = sha256(raw).hexdigest()
        return raw

    def read(self, path):
        return json.loads(self.bytes(path))


def portable(path):
    # Experiment 11 embedded absolute paths from the original workspace.
    return Path("experiments/" + str(path).split("experiments/", 1)[1])


def historic_rows(sources, path):
    return {(row["case_id"], row["finding_id"]): row for row in sources.read(path)["findings"]}


def packed(lines):
    return " ".join(lines.split())


def line_members(block, quote):
    normalized = packed(quote)
    return [
        n for n, line in enumerate(block["text"].splitlines(), 1)
        if RAW_START.match(line) and (normalized in packed(line) or packed(line) in normalized)
    ]


def locator(case, block, line, suffix=""):
    return f"{case}#{block}:L{line}" + (f":{suffix}" if suffix else "")


def prefer_paths(sources, case_index):
    pilot_ref = PILOT / "reference-decisions.json"
    paths = {
        row["case_id"]: portable(row["parent_result"]["path"])
        for row in sources.read(pilot_ref)["references"] if row.get("parent_result")
    }
    pool_sample = case_index["pooltogether-draw-h2"]["sample_id"]
    paths["pooltogether-draw-h2"] = (
        RESULTS / f"20261031-pool-drawmanager-human-review-v1/cases/{pool_sample}/result.json"
    )
    main = RESULTS / "20261031-judge-remaining-all-v2-finalization/effective-summary.json"
    rerun = RESULTS / "20261031-rule-rejudge7-v3-finalization-scope-projection/seven-case-effective-summary.json"
    for index in (main, rerun):
        for row in sources.read(index)["cases"]:
            if row.get("result_path"):
                paths[row["case_id"]] = portable(row["result_path"])
    final_manual = {
        ("backd-h1", "F-1"), (PICKLE, "F-4"), ("unlock-m8", "F-1"),
    }
    for row in sources.read(CLOSE / "closed-reviews.json")["cases"]:
        if (row["case_id"], row.get("finding_id")) in final_manual:
            paths[row["case_id"]] = portable(row["result_path"])
    historical = sources.read(BASE / "manifest.json")["evaluation"]
    paths.update({
        case: portable(path) for case, path in historical["case_result_overrides"].items()
    })
    return paths


def source_digest(sources, raw_case, block):
    block_source = Path(block["source"]).name
    input_path = BASE / f"prepared/20261030-v1/inputs/{raw_case['sample_id']}/src/{block_source}"
    raw = sources.bytes(input_path)
    start, end = map(int, block["source_mapping"].rsplit("#", 1)[1].split("-"))
    return raw, "\n".join(raw.decode().splitlines()[start - 1:end])


def function_text(section, name):
    match = re.search(rf"\bfunction\s+{name}\s*\(", section)
    assert match, name
    start = match.start()
    body = section.index("{", start)
    depth = 1
    for end in range(body + 1, len(section)):
        depth += (section[end] == "{") - (section[end] == "}")
        if not depth:
            return section[start:end + 1]
    raise ValueError(name)


def verify_shared_implementations(sources, cases, blocks):
    def same(rows, symbol=None, *, full=False):
        representations = []
        for case, block_id in rows:
            raw, section = source_digest(sources, cases[case], blocks[case][block_id])
            selected_text = function_text(section, symbol) if symbol else section
            representations.append(raw if full else selected_text.encode())
        assert len(set(representations)) == 1, (rows, symbol)
        return sha256(representations[0]).hexdigest()

    pooltogether_rows = [
        ("pooltogether-draw-h2", "B-2"), ("pooltogether-prize-m6", "B-3"), ("vault-h4", "B-1"),
    ]
    vader_v1_rows = [("vader-h14", "B-3"), ("vader-m1", "B-3"), ("vader-m11", "B-3")]
    vader_v2_rows = [("vader-v2-h21", "B-3"), ("vader-v2-m21", "B-2")]
    traitforge_rows = [("traitforge-h6", "B-3"), ("traitforge-h6", "B-6"), ("traitforge-m17", "B-2")]
    return {
        "MIMO BoringBatchable section": same([("mimo-h4", "B-1"), ("mimo-m6", "B-1")]),
        "PoolTogether PrizePool.claimPrize function": same(pooltogether_rows, "claimPrize"),
        "Vader V1 Pools.sol frozen file": same(vader_v1_rows, full=True),
        "Vader V2 UniswapV2Pair section": same(vader_v2_rows),
        "TraitForge EntropyGenerator section": same(traitforge_rows),
    }


def gt_table(sources, hits):
    targets = defaultdict(set)
    projection = sources.read(CLOSE / "expanded-gt-projection.json")["cases"]
    for case, case_row in projection.items():
        for row in case_row["references"]:
            identity = (case, row["reference_id"])
            if row["decision"] != "matched" or identity not in hits:
                continue
            for fid in row.get("finding_ids", []):
                targets[case, fid].add(identity)
            for extra in row.get("additional_matching_reports", []):
                targets[extra["case_id"], extra["finding_id"]].add(identity)
    for key, target in GT_OVERRIDES.items():
        assert target in hits, (key, target)
        targets[key] = {target}
    return targets


def count_fp(claims):
    return len({row["group_id"] for row in claims if row["status"] == "fp"})


def build():
    sources = Sources()
    manifest = sources.read(RESCORE / "manifest.json")
    adjudications = sources.read(RESCORE / "adjudications.json")
    selected = set(manifest["cases"])
    registry_bytes = gzip.decompress(sources.bytes(Path(manifest["registry_snapshot"])))
    assert sha256(registry_bytes).hexdigest() == manifest["registry_sha256"]
    registry = json.loads(registry_bytes)
    registry_cases = {row["case_id"]: row for row in registry["cases"]}
    case_index_path = Path(manifest["report_index"])
    case_index = {row["case_id"]: row for row in sources.read(case_index_path)["cases"]}
    paths = prefer_paths(sources, case_index)

    hits = {(row["case"], row["finding"]): row for row in adjudications["reviews"] if row["status"] == "hit"}
    targets = gt_table(sources, hits)
    archives = {
        "historical_final_fp": CLOSE / "fp.json",
        "historical_pilot_fp": PILOT / "fp.json",
        "historical_test_scope": CLOSE / "scope-exclusions.json",
        "historical_non_ac": CLOSE / "non-access-control-findings.json",
        "historical_existing_gt": CLOSE / "existing-gt-associations.json",
        "vader_v2_test_scope": RESULTS / "20261101-vader-test-code-scope-v2/scope-audit.json",
        "gro_test_scope": RESULTS / "20261031-gro-mock-scope-v1/excluded-findings.json",
    }
    final_fp = historic_rows(sources, archives["historical_final_fp"])
    pilot_fp = historic_rows(sources, archives["historical_pilot_fp"])
    scope_rows = historic_rows(sources, archives["historical_test_scope"])
    non_ac = historic_rows(sources, archives["historical_non_ac"])
    assert not set(final_fp) & set(pilot_fp)
    assert sources.read(CLOSE / "FINAL-METRICS.json")["fp_reports"] == len(final_fp)
    sources.read(archives["vader_v2_test_scope"])
    sources.read(archives["gro_test_scope"])
    sources.read(archives["historical_existing_gt"])
    sources.bytes(Path("misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md"))
    sources.read(CLOSE / "source-and-report-associations.json")
    for path, digest in manifest["files"].items():
        if path not in sources.files:
            sources.bytes(Path(path))
        assert sources.files[path] == digest, path

    raw_index = {}
    blocks = {}
    line_rows = {}
    all_claims = {}
    old_fp_status = Counter()
    excluded = []
    for case, case_row in sorted(case_index.items()):
        bundle_path = case_index_path.parent / case_row["prepared"] / "bundle.json"
        bundle = sources.read(bundle_path)
        blocks[case] = {block["id"]: block for block in bundle["report_blocks"]}
        count = len(blocks[case])
        assert count == case_row["report_block_count"]
        if case not in selected:
            excluded.append({
                "case": case, "blocks": list(blocks[case]), "bundle": bundle_path.as_posix(),
                "historical_fp_findings": sorted(fid for c, fid in final_fp if c == case),
                "reason": f"registry 254 分类／目录为 {registry_cases[case]['status']} / {registry_cases[case]['directory']}。",
            })
            continue
        assert sources.files[bundle_path.as_posix()] == manifest["cases"][case]["bundle_sha256"]
        for block_id, block in blocks[case].items():
            line_records = {}
            for n, line in enumerate(block["text"].splitlines(), 1):
                if RAW_START.match(line):
                    fn = RAW_FUNCTION.search(line)
                    line_records[n] = {"line": n, "entry": fn[1] if fn else None, "claim_ids": []}
            line_rows[case, block_id] = line_records
        raw_index[case] = {
            "sample": bundle["sample_id"], "bundle": bundle_path.as_posix(),
            "judge_result": paths[case].as_posix() if case in paths and count else None,
            "blocks": [{
                "id": block["id"], "kind": block["kind"], "contract": block["contract"],
                "source_mapping": block.get("source_mapping"), "lines": list(line_rows[case, block["id"]].values()),
            } for block in blocks[case].values()],
        }
        if not count:
            continue
        result_path = paths[case]
        result = sources.read(result_path)
        assert result["case_id"] == case and result_path.parent.name == bundle["sample_id"]
        for finding in result["findings"]:
            fid = finding["id"]
            key = (case, fid)
            evidence = finding["evidence"]
            all_diagnostic = all(blocks[case][item["block_id"]]["kind"] == "tx_origin_final" for item in evidence)
            assert evidence, key
            relevant_blocks = {item["block_id"] for item in evidence}
            mapped = {(item["block_id"], n) for item in evidence
                      for n in line_members(blocks[case][item["block_id"]], item["quote"])}
            if key == (EAI, "F-1"):
                mapped.add(("B-1", 4))
            if key == (HPAY, "F-2"):
                mapped.add(("B-2", 2))
            assert mapped, (key, evidence)
            candidate_hits = {
                identity for identity, hit in hits.items()
                if identity[0] == case and relevant_blocks.intersection(hit["blocks"])
            }
            old_fp = final_fp.get(key) or pilot_fp.get(key)
            archival_row = "historical_final_fp" if key in final_fp else "historical_pilot_fp"
            if all_diagnostic:
                status = "diagnostic"
                reason = "原输出仅记 Uses tx.origin as condition，未陈述具体授权失效、受保护对象或越权效果。"
                target = []
                archival_row = None if old_fp is None else archival_row
            elif key in GT_OVERRIDES and key[0].startswith("vader-"):
                status, target = "gt", sorted(targets[key])
                reason = "registry 254 的 Vader M-17 覆盖同版 redeemToMember 主张及两份同源副本。"
                archival_row = "historical_final_fp"
            elif key == (HPAY, "F-2"):
                status, target = "fp", []
                archival_row = "historical_existing_gt"
                reason = (
                    "旧结案只在收窄为顶层首次初始化所达的税费写入时关联 AC-INIT-HPAY-01。"
                    "原报告独立声称外部调用者可直接经这些辅助入口设置税配置；"
                    "旧复核确认 onlyInitializing 使独立调用回滚，顶层初始化无外部回调。"
                    "真正的顶层首次授权缺口已由 F-6 明确报告。"
                )
            elif old_fp is not None:
                status, target = "fp", []
                reason = old_fp["reason"]
            elif key in scope_rows or (case, fid) == ("vader-v2-m21", "F-4") or (
                case == "gro-h3" and finding["status"] == "out_of_scope"
            ):
                status, target = "test_scope", []
                archival_row = (
                    "historical_test_scope" if key in scope_rows else
                    "gro_test_scope" if case == "gro-h3" else "vader_v2_test_scope"
                )
                reason = scope_rows.get(key, {}).get("reason") or finding.get("scope_review", {}).get("reason") or (
                    "该主张落在已明确划出生产目标的 MockUniswapV2Factory。"
                )
            elif key in non_ac or finding["status"] == "out_of_scope":
                status, target = "non_ac", []
                archival_row = "historical_non_ac"
                reason = (
                    non_ac[key]["title"] if key in non_ac else
                    "沿用同一 BTC2X distributeToken 非权限算术主张的结案投影。"
                )
                assert key in non_ac or "0x6e58b4" in case, key
            else:
                # A block's GT label alone does not decide any unreviewed claim.
                # The fallback covers frozen Judge-positive claims with one
                # semantically checked current GT. Earlier overrides handle
                # ambiguous candidates, explicit human changes and aliases.
                judge_accepted = finding["status"] in {"known_tp", "extra_tp"}
                target = sorted(targets[key] or (candidate_hits if judge_accepted else set()))
                status = "gt" if len(target) == 1 else "pending"
                archival_row = None
                reason = (
                    hits[target[0]]["reason"] if len(target) == 1 else
                    "当前冻结裁决不足以把这条具体主张唯一对应到既有 GT 或确认误报。"
                )
                if len(target) == 1 and target[0][0] != case:
                    reason = f"同源报告关联已命中的 {target[0][0]}/{target[0][1]}。{reason}"
                if len(target) == 1 and (finding.get("human_review") or {}).get("reason"):
                    reason = finding["human_review"]["reason"]
            if old_fp is not None:
                old_fp_status[archival_row, status] += 1
            for fragment_id, claim in FRAGMENT.get(key, ((fid, finding["summary"]),)):
                fragment_status = "fp" if fragment_id == "F-8:caller-role" else status
                fragment_archive = "historical_final_fp" if fragment_id == "F-8:caller-role" else archival_row
                suffix = fragment_id.split(":", 1)[-1] if ":" in fragment_id else ""
                if key == (HPAY, "F-1"):
                    suffix = "base-config-role"
                elif key == (HPAY, "F-2"):
                    suffix = "tax-config"
                for block_id, n in mapped:
                    line_rows[case, block_id][n]["claim_ids"].append(fragment_id)
                refs = [locator(case, block_id, n, suffix) for block_id, n in sorted(mapped)]
                record = {
                    "case": case, "normalized": fid, "claim": claim, "status": fragment_status,
                    "members": refs, "reason": reason, "gt": ["/".join(pair) for pair in target],
                }
                if fragment_archive:
                    record["review_source"] = fragment_archive
                if fragment_id == "F-8:caller-role":
                    record["reason"] = "同版 m1/F-4 与 m11/F-4 的公开角色限制主张沿用 FP；引文中的 token 种类校验另有范围裁决。"
                    record["inherited_from"] = ["vader-m1/F-4", "vader-m11/F-4"]
                all_claims[case, fragment_id] = record

    source_identity = verify_shared_implementations(sources, case_index, blocks)
    groups = []
    claimed = set()
    for (gid, project, claim), keys in MERGES.items():
        evidence = [all_claims[key] for key in keys]
        assert set(keys).isdisjoint(claimed) and all(row["status"] == "fp" for row in evidence), (gid, keys)
        claimed.update(keys)
        groups.append({
            "id": gid, "project": project, "claim": claim,
            "reason": evidence[0]["reason"], "members": sorted({m for row in evidence for m in row["members"]}),
            "historical_claims": [f"{case}/{fid}" for case, fid in keys],
        })
        for row in evidence:
            row["group_id"] = gid
    for (case, fid), row in sorted(all_claims.items()):
        if row["status"] != "fp" or (case, fid) in claimed:
            continue
        gid = f"{case}/{fid}"
        row["group_id"] = gid
        groups.append({
            "id": gid, "project": registry_cases[case]["project"], "claim": row["claim"],
            "reason": row["reason"], "members": row["members"], "historical_claims": [gid],
        })

    pending = [row for row in all_claims.values() if row["status"] == "pending"]
    block_kinds = Counter(block["kind"] for case in selected for block in blocks[case].values())
    block_contents = Counter()
    line_counts = Counter()
    for case, case_row in raw_index.items():
        for block in case_row["blocks"]:
            items = block["lines"]
            block_id = block["id"]
            if not items:
                assert re.search(r"no vulnerability", blocks[case][block_id]["text"], re.I), (case, block_id)
                block["status"] = "negative"
            elif block["kind"] == "tx_origin_final":
                assert all("Uses tx.origin as condition." in line for line in blocks[case][block_id]["text"].splitlines() if RAW_START.match(line))
                block["status"] = "diagnostic"
            else:
                block["status"] = "assertions"
            block_contents[block["status"]] += 1
            for line in items:
                if not line["claim_ids"]:
                    pending.append({
                        "case": case, "members": [locator(case, block_id, line["line"])],
                        "claim": line["entry"], "reason": "原始主张未能对应到冻结归一化证据。",
                    })
                assert len(line["claim_ids"]) == len(set(line["claim_ids"]))
                line_counts[block["status"]] += 1

    tp = len({row["root"] for row in hits.values()})
    roots = adjudications["root_count"]
    assert tp == adjudications["root_hits"] == 83
    assert roots == 171
    assert len(selected) == len(raw_index) == 117
    assert len(hits) == 101
    assert block_kinds == {"taint_final": 223, "tx_origin_final": 13}
    assert block_contents == {"assertions": 175, "negative": 48, "diagnostic": 13}
    assert sum(old_fp_status.values()) + sum(len(row["historical_fp_findings"]) for row in excluded) == len(final_fp) + len(pilot_fp)
    assert all(row["members"] and row["id"] for row in groups)
    assert len({row["id"] for row in groups}) == len(groups)
    claims = list(all_claims.values())
    assert count_fp(claims) == count_fp(claims + claims) == len(groups)
    hit_identities = {"/".join(identity) for identity in hits}
    assert {identity for row in claims if row["status"] == "gt" for identity in row["gt"]} == hit_identities

    return {
        "experiment": 270,
        "tool": "ACTaint",
        "registry_version": registry["registry_version"],
        "tp": tp, "fn": roots - tp, "fp_unique": len(groups),
        "precision": tp / (tp + len(groups)), "precision_provisional": bool(pending),
        "scope": {
            "selected_cases": len(selected),
            "cases_without_report_blocks": sum(not row["blocks"] for row in raw_index.values()),
            "historical_cases_excluded_in_registry_254": excluded,
            "report_blocks": dict(block_kinds),
            "block_contents": dict(block_contents),
            "report_lines": dict(line_counts),
            "normalized_claims_after_fragment_split": dict(Counter(row["status"] for row in all_claims.values())),
            "reviewed_fp_input_claims": {
                label: {status: n for (archive, status), n in sorted(old_fp_status.items()) if label == archive}
                for label in ("historical_final_fp", "historical_pilot_fp")
            },
            "reopened_literal_claims": ["HPAY F-2：直接辅助调用可写税配置，与 F-6 顶层首次初始化分开裁决。"],
            "verified_shared_source_sha256": source_identity,
        },
        "notes": [
            "按 registry 254 已登记的 171 个独立根因计召回，83 TP 沿用实验 264，新增模型请求为零。",
            "沿用旧版同一具体主张的人工、源码代理及 Judge 结案证据。早期七案结案的五个 FP 单列补入，136 是实验 11 最终台账的历史条数。",
            "tx_origin_final 的 13 块仅有 Uses tx.origin as condition 诊断。显式表述扣减 tx.origin 等效果的 taint_final 仍逐项计分。",
            "同块及同一归一化 finding 可含多个主张。Vader M-17 只吸收赎回主张，B-8 的初始化及扣款另有各自 GT。Vader M-11 的 transferOut 同行分别记 swap 与 burnSynth 收款，H-14 的 deploySynth 同行分别裁决角色与 token 校验。",
            "HPAY 的旧结案将 F-2 收窄为顶层初始化的关联描述。原文关于直接调用税配置辅助入口的独立主张由同一结案的 onlyInitializing 反证裁为 FP。顶层首次抢占仍由 F-6 支撑。",
            "归并要求同协议同版实现、同授权主张与同效果。PoolTogether 奖金支付与费用记账、Vader burnSynth 的池余额消耗与收款主张，以及不同协议的 Pair/Router 相似主张分别计数。",
            "当前 FP 表是历史存档的离线复用，其中部分只有 Judge 或当时暂定人工否决，不能解释为均经独立人工复核或已证明入口安全。",
            "按历史用户裁决将生产目标之外的测试替身和单列非权限事项剔除，保留 Pickle F-2 等当时明确结案为 FP 的主张。",
        ],
        "inputs": sorted(sources.files),
        "input_sha256": dict(sorted(sources.files.items())),
        "review_sources": {key: path.as_posix() for key, path in archives.items()},
        "raw_index": raw_index,
        "gt_matches": list(hits.values()),
        "claims": {f"{case}/{fid}": row for (case, fid), row in sorted(all_claims.items())},
        "groups": sorted(groups, key=lambda row: row["id"]),
        "pending": pending,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="Rebuild the work product from frozen sources.")
    args = cli.parse_args()
    report = build()
    if args.write:
        OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    else:
        assert json.loads(OUTPUT.read_text()) == report, "ACTaint projection differs from recomputation"
    print(json.dumps({
        k: report[k] for k in ("tp", "fn", "fp_unique", "precision", "precision_provisional", "scope", "pending")
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
