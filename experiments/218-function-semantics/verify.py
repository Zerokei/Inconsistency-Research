"""Independently check frozen source spans and selected function semantics."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXPECTED_SAMPLES = {
    16: ("dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report", "ShadowFi", "burn(address,uint256)"),
    46: ("dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report", "LevErc20", "approveToken(address,address,uint256)"),
    65: ("dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report", "EAI_TokenERC", "EAI_TokenERC20(uint256,string,string)"),
    77: (
        "dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report", "ExchangeV4",
        "fillSellOrder(address,address,uint256,uint256,uint256,uint256,uint256,uint256,address,bytes,address)",
    ),
    99: ("maia-2023-05-h30", "UlyssesRouter", "addLiquidity(uint256,uint256,uint256)"),
}
ENTRY_LINES = {16: 961, 46: 2683, 65: 33, 77: 1610, 99: 4680}
PROBE = """// UTF-8 字节与 CRLF 行边界
pragma solidity 0.8.18;

contract LedgerProbe {
    mapping(address => uint256) private credits;

    function balanceOf(address who) external view returns (uint256) {
        return credits[who];
    }

    function shift(address beneficiary, uint256 quantity, bool skip) external returns (uint256) {
        if (skip) return 0;
        return _shift(beneficiary, quantity);
    }

    function _shift(address recipient, uint256 amount) private returns (uint256) {
        require(credits[msg.sender] >= amount);
        credits[msg.sender] -= amount;
        credits[recipient] += amount;
        return amount;
    }
}
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def require(predicate, message):
    if not predicate:
        raise AssertionError(message)


def mappings(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from mappings(child)
    elif isinstance(value, list):
        for child in value:
            yield from mappings(child)


def verify_spans(document, sources, label):
    count = 0
    for node in mappings(document):
        if "start_byte" not in node:
            continue
        digest = node["source_sha256"]
        require(digest in sources, f"{label}: unknown evidence source {digest}")
        data = sources[digest]
        start, end = node["start_byte"], node["end_byte"]
        require(0 <= start < end <= len(data), f"{label}: invalid byte span {start}:{end}")
        start_line = data.count(b"\n", 0, start) + 1
        end_line = data.count(b"\n", 0, end - 1) + 1
        require((node["start_line"], node["end_line"]) == (start_line, end_line),
                f"{label}: wrong line mapping for bytes {start}:{end}")
        require(node["text"].encode("utf-8") == data[start:end],
                f"{label}:{start_line}: evidence text differs from source bytes")
        count += 1
    require(count > 0, f"{label}: no source spans")
    return count


def run_demo(*args):
    result = subprocess.run(
        ["uv", "run", "--offline", "--no-sync", "python", str(HERE / "demo.py"), *map(str, args)],
        cwd=ROOT, capture_output=True, text=True,
    )
    require(result.returncode == 0, f"demo.py failed:\n{result.stdout}{result.stderr}")


def verify_sources(manifest):
    registry_data = gzip.decompress((HERE / manifest["registry"]).read_bytes())
    require(sha(registry_data) == manifest["registry_sha256"] ==
            "aeb5eb2b254f69ffa657e7107c8d1bc12f7ecca00e0b2852a9334e919a17dcb0",
            "frozen registry SHA-256 mismatch")
    registry = json.loads(registry_data)
    require(registry["registry_version"] == manifest["registry_version"] == 247, "wrong registry version")
    members = {row["case_id"]: row for row in registry["cases"]}
    listed_ids = [row["id"] for row in manifest["samples"]]
    require(len(listed_ids) == len(EXPECTED_SAMPLES) and set(listed_ids) == set(EXPECTED_SAMPLES),
            "wrong frozen sample set")
    sources = {}
    for sample in manifest["samples"]:
        number, target = sample["id"], sample["target"]
        identity = sample["case_id"], target["contract"], target["signature"]
        require(identity == EXPECTED_SAMPLES[number], f"#{number}: sample identity differs")
        require(target["function"] == target["signature"].split("(", 1)[0], f"#{number}: target name differs")
        source = sample["source"]
        path = Path(source["path"])
        registry_case = members[sample["case_id"]]
        require(path.parent == Path("datasets", "test_cases", sample["case_id"], "buggy"),
                f"#{number}: source is outside registered buggy inputs")
        registry_row, = [row for row in registry_case["source_files"] if row["path"] == source["path"]]
        data = (ROOT / path).read_bytes()
        digest = sha(data)
        require(digest == registry_row["sha256"] == source["sha256"], f"#{number}: source SHA-256 differs")
        require(registry_row.get("target_scope") is source["target_scope"] is None,
                f"#{number}: registered source scope changed")
        sources[digest] = data
    return sources


def verify_packet(packet, sample, source_data, registry_version):
    number = sample["id"]
    label = f"#{number}"
    require(packet["schema_version"] == "218-source-ir-v1", f"{label}: wrong packet schema")
    require(packet["sample"] == {key: sample[key] for key in ("id", "case_id", "target")},
            f"{label}: packet sample identity differs")
    require(packet["registry_version"] == registry_version, f"{label}: packet registry version differs")
    require(packet["source"] == sample["source"], f"{label}: packet source metadata differs")
    require(packet["compiler"].split("+")[0] == sample["compiler_version"], f"{label}: compiler version differs")
    ir = packet["ir"]
    root = ir["frames"][0]
    declaration = root["declaration"]
    require(declaration["contract"] == sample["target"].get("declaring_contract", sample["target"]["contract"]),
            f"{label}: entry frame declaration contract differs")
    require(declaration["signature"] == sample["target"]["signature"], f"{label}: entry signature differs")
    require(declaration["evidence"]["start_line"] == ENTRY_LINES[number], f"{label}: wrong definition selected")
    require((ir["entry"]["host"], ir["entry"]["kind"], ir["entry"]["frame"]) ==
            (sample["target"]["contract"], "function", root["id"]), f"{label}: wrong entry IR")
    frame_ids = [item["id"] for item in ir["frames"]]
    require(len(frame_ids) == len(set(frame_ids)), f"{label}: duplicate frame IDs")
    require(all(row["frame"] in frame_ids for row in ir["effects"] + ir["conditions"]),
            f"{label}: fact refers to an unknown frame")
    digest = sample["source"]["sha256"]
    return verify_spans(ir, {digest: source_data[digest]}, label)


def with_origin(term, origin):
    return isinstance(term, dict) and origin in term.get("origins", [])


def on_line(rows, line):
    return [row for row in rows if (row.get("evidence") or {}).get("start_line") == line]


def call_on_line(ir, line, signature, kind=None):
    return one([
        row for row in ir["frames"] if (row.get("callsite") or {}).get("start_line") == line and
        (row.get("declaration") or {}).get("signature") == signature and (kind is None or row["kind"] == kind)
    ], f"line {line}: call {signature}")


def parameter(ir, name):
    return next(row["id"] for row in ir["parameters"] if row["name"] == name)


def has_condition(ir, row, line, holds=None):
    traversed = set()
    conditions = {condition["id"]: condition for condition in ir["conditions"]}

    def matches(ids):
        for condition_id in ids:
            if condition_id in traversed:
                continue
            traversed.add(condition_id)
            condition = conditions[condition_id]
            if on_line([condition], line) and (holds is None or condition["holds"] == holds):
                return True
            if any(matches(branch) for branch in condition.get("alternatives", [])):
                return True
        return False

    return matches(row["conditions"])


def one(rows, message):
    require(len(rows) == 1, f"{message}: expected one, got {len(rows)}")
    return rows[0]


def writes(ir):
    return [row for row in ir["effects"] if row["kind"] == "state_write"]


def storage_key(row):
    segment, = row["storage"]["segments"]
    return segment["key"]


def verify_shadowfi(ir):
    rows = writes(ir)
    account, amount = parameter(ir, "account"), parameter(ir, "_amount")
    for line, in_swap in ((687, False), (702, True)):
        debit = one(on_line(rows, line), f"#16:{line} balance debit")
        require(debit["operation"] == "subtract" and debit["ledger"]["role"] == "balance",
                f"#16:{line} should subtract a balance")
        require(with_origin(storage_key(debit), account) and with_origin(debit["delta"], amount),
                f"#16:{line} wrong debit account or delta")
        require(has_condition(ir, debit, 679, in_swap), f"#16:{line} wrong inSwap path")
    for line, in_swap in ((690, False), (703, True)):
        credit = one(on_line(rows, line), f"#16:{line} balance credit")
        require(credit["operation"] == "add" and storage_key(credit)["text"] == "DEAD",
                f"#16:{line} wrong recipient or update kind")
        require(with_origin(credit["delta"], amount) and has_condition(ir, credit, 679, in_swap),
                f"#16:{line} wrong credit amount origin or path")
    simple = one(on_line(rows, 703), "#16:703 basic credit")
    standard = one(on_line(rows, 690), "#16:690 standard credit")
    require(simple["delta"]["text"] == "_amount" and standard["delta"]["text"] != "_amount",
            "#16: must distinguish full and fee-adjustable DEAD credit")
    movement = [row for row in ir["effects"] if row["kind"] == "balance_movement"]
    require(len(movement) == 2 and {row["equal_delta_expression"] for row in movement} == {True, False} and
            all(with_origin(row["from"], account) and row["to"]["text"] == "DEAD" for row in movement),
            "#16: derived movements should preserve direct account debit and both credit expressions")
    burn_event = one(on_line([row for row in ir["effects"] if row["kind"] == "event"], 964), "#16:964 burn event")
    require(burn_event["name"] == "burnTokens" and with_origin(burn_event["arguments"][1], amount),
            "#16: burn event value should use requested amount")
    require(not any((row.get("ledger") or {}).get("role") in ("supply", "allowance") for row in rows),
            "#16: direct supply or allowance write incorrectly attributed to burn")


def verify_eai(ir):
    require(ir["entry"]["visibility"] == "public", "#65: entry visibility should be public")
    rows = writes(ir)
    require([(row["target"], row["operation"]) for row in rows] == [
        ("totalSupply", "set"), ("balanceOf[msg.sender]", "set"), ("name", "set"), ("symbol", "set"),
    ], "#65: expected four ordered overwrites")
    supply, balance, name, symbol = rows
    require(with_origin(supply["value"], parameter(ir, "initialSupply")) and
            "10 **" in supply["value"]["text"] and "decimals" in supply["value"]["text"],
            "#65: supply scaling differs")
    require(with_origin(storage_key(balance), "sender:entry") and
            ("totalSupply" in balance["value"]["text"] or balance["value"]["text"] == supply["value"]["text"]),
            "#65: incorrect balance holder or assigned value")
    require(with_origin(name["value"], parameter(ir, "tokenName")) and
            with_origin(symbol["value"], parameter(ir, "tokenSymbol")), "#65: wrong metadata inputs")
    relation = one([row for row in ir["effects"] if row["kind"] == "supply_and_balance_set"],
                   "#65: linked supply and balance assignments")
    require(set(relation["basis_effects"]) == {supply["id"], balance["id"]} and
            relation["supply_value"] == supply["value"], "#65: derived relationship must link both writes")


def verify_curve(ir):
    allowance = call_on_line(ir, 2452, "allowance(address,address)")
    owner, spender = allowance["arguments"]
    require(with_origin(owner, "execution:entry") and with_origin(spender, parameter(ir, "spender")),
            "#46: allowance owner and spender in token call")
    require(has_condition(ir, allowance, 2452, False), "#46: allowance read loses zero-amount short circuit")
    require(any("token.allowance" in row["evidence"]["text"] for row in on_line(ir["conditions"], 2452)),
            "#46: missing zero-existing-allowance condition")
    grants = [row for row in ir["effects"] if row["kind"] == "allowance_grant_intent"]
    require(grants and all(
        with_origin(row["owner"], "execution:entry") and with_origin(row["asset"], parameter(ir, "token")) and
        with_origin(row["spender"], parameter(ir, "spender")) and with_origin(row["amount"], parameter(ir, "_amount"))
        for row in grants
    ), "#46: incorrect allowance intent asset, owner, spender, or amount lineage")
    require(not any(row["implementation_scope"] == "entry_execution_scope" for row in writes(ir)),
            "#46: approval should remain an external call intent")


def verify_exchange(ir):
    buyer, seller = parameter(ir, "buyer"), parameter(ir, "seller")
    price, token_id, quantity = (parameter(ir, name) for name in ("price", "tokenId", "quantity"))
    payment = call_on_line(ir, 1974, "allowance(address,address)")
    owner, spender = payment["arguments"]
    require(with_origin(owner, buyer) and with_origin(spender, "execution:entry"),
            "#77: payment allowance owner and spender")
    require(has_condition(ir, payment, 1625, False), "#77: ERC20 allowance should follow nonzero payment-token branch")
    for line in (1254, 1348, 1626, 1645, 1650, 1653, 1656, 1908, 1910):
        require(on_line(ir["conditions"], line), f"#77:{line} missing key condition")
    seller_signature = one(on_line(ir["conditions"], 1650), "#77:1650 seller signature guard")
    require(with_origin(seller_signature["predicate"], seller) and
            not with_origin(seller_signature["predicate"], buyer), "#77: seller signature parameter scope")
    erc721 = call_on_line(ir, 2134, "transferFrom(address,address,uint256)")
    erc1155 = call_on_line(ir, 2142, "safeTransferFrom(address,address,uint256,uint256,bytes)")
    for frame in (erc721, erc1155):
        require(all(with_origin(argument, origin) for argument, origin in
                    zip(frame["arguments"][:3], (seller, buyer, token_id), strict=True)),
                "#77: NFT transfer seller, buyer or token ID binding")
    require(len(erc721["arguments"]) == 3 and with_origin(erc1155["arguments"][3], quantity),
            "#77: ERC721 token ID or ERC1155 quantity distinction")
    cancellation = call_on_line(ir, 1897, "cancelPreviousSellOrders(address,address,uint256)")
    frame_order = [row["id"] for row in ir["frames"]]
    require(frame_order.index(cancellation["id"]) < min(frame_order.index(frame["id"]) for frame in (erc721, erc1155)),
            "#77: cancellation registry called before NFT transfer")
    payments = [row for row in ir["effects"] if row["kind"] == "asset_transfer_intent" and row.get("family") == "erc20"]
    require(len(payments) >= 3 and all(
        with_origin(row["from"], buyer) and with_origin(row["operator"], "execution:entry") and
        with_origin(row["amount"], price) and has_condition(ir, row, 1910, True)
        for row in payments
    ), "#77: ERC20 recipients must be reached under positive price, using buyer and exchange roles")
    native = [row for row in ir["frames"] if (row.get("callsite") or {}).get("start_line") == 1042]
    require(len(native) == 3 and all(
        with_origin(row.get("msg_value"), "value:entry") and not with_origin(row.get("msg_value"), price) and
        has_condition(ir, row, 1908, True) for row in native
    ), "#77: three native payout sites should use received msg.value under native branch")


def verify_ulysses(ir):
    deposit = call_on_line(ir, 4683, "deposit(uint256,address)", "external")
    compatible = call_on_line(ir, 4683, "deposit(uint256,address)", "external_candidate")
    assets, receiver = deposit["arguments"]
    require(compatible["parent"] == deposit["id"] and compatible["sender"] == deposit["sender"] and
            compatible["arguments"] == deposit["arguments"] and with_origin(deposit["sender"], "execution:entry") and
            with_origin(receiver, "sender:entry") and with_origin(assets, parameter(ir, "amount")),
            "#99: pool caller, asset amount or share receiver")
    require(any(row["reason"] == "external_instance_identity_unverified" and
                row.get("candidate_frame") == compatible["id"] for row in ir["unresolved"]),
            "#99: compatible pool body requires runtime instance caveat")
    cache = one(on_line(writes(ir), 4669), "#99:4669 pool cache write")
    require(with_origin(storage_key(cache), parameter(ir, "poolId")) and has_condition(ir, cache, 4664, True),
            "#99: cache write requires cache miss and original poolId key")
    approval = one([row for row in ir["effects"] if row["kind"] == "allowance_grant_intent"],
                   "#99: cache-miss allowance intent")
    require(with_origin(approval["owner"], "execution:entry") and has_condition(ir, approval, 4664, True) and
            approval["selector"] == "0x095ea7b3" and approval["amount"]["text"] == "type(uint256).max",
            "#99: cache miss should request max Router allowance")
    pull = one([row for row in ir["effects"] if row["kind"] == "asset_transfer_intent" and
                row.get("selector") == "0x23b872dd"], "#99: compiled deposit underlying pull")
    require(with_origin(pull["from"], "execution:entry") and not with_origin(pull["from"], "sender:entry") and
            pull["operator"]["text"] == pull["to"]["text"] and with_origin(pull["amount"], parameter(ir, "amount")),
            "#99: Pool should pull assets from router into itself")
    share_credit = one(on_line(writes(ir), 1942), "#99:1942 LP share credit")
    require(share_credit["implementation_scope"] == "conditional_compiled_body" and
            share_credit["operation"] == "add" and with_origin(storage_key(share_credit), "sender:entry") and
            has_condition(ir, share_credit, 2720, True),
            "#99: declared pool body should conditionally credit LP shares to original caller")
    min_output = on_line(ir["conditions"], 4685)
    returned = "return:" + deposit["id"]
    require({row["holds"] for row in min_output} == {True, False} and all(
        with_origin(row["predicate"], returned) and with_origin(row["predicate"], parameter(ir, "minOutput"))
        for row in min_output
    ) and with_origin(ir["frames"][0]["return_value"], returned),
            "#99: shares returned by deposit should be checked and returned by the router")
    add_liquidity = call_on_line(ir, 4356, "ulyssesAddLP(uint256,bool)")
    require(add_liquidity["return_value"]["kind"] == "unmodeled_assembly_value" and
            with_origin(add_liquidity["return_value"], parameter(ir, "amount")),
            "#99: assembly-dependent share amount must stay unknown, preserving input amount lineage")


def verify_facts(number, ir):
    require(not any(row["kind"] == "creation_intent" and "[]" in row["requested_type"] for row in ir["effects"]),
            f"#{number}: memory array allocation mislabeled contract creation")
    checks = {16: verify_shadowfi, 46: verify_curve, 65: verify_eai, 77: verify_exchange, 99: verify_ulysses}
    checks[number](ir)


def verify_probe_facts(ir):
    debit, credit = writes(ir)
    require((debit["operation"], credit["operation"]) == ("subtract", "add"), "probe: storage update directions")
    require(all(row["ledger"]["basis"] == "direct_typed_getter" for row in (debit, credit)),
            "probe: balance getter evidence should name the unfamiliar storage")
    require(with_origin(storage_key(debit), "sender:entry") and
            with_origin(storage_key(credit), parameter(ir, "beneficiary")), "probe: incorrect key lineage")
    require(all(with_origin(row["delta"], parameter(ir, "quantity")) and has_condition(ir, row, 12, False)
                for row in (debit, credit)), "probe: missing early-return path or numeric argument binding")


def verify_files(manifest):
    files = manifest["files"]
    for filename, digest in files.items():
        require(sha((HERE / filename).read_bytes()) == digest, f"{filename}: artifact SHA-256 differs")
    output_paths = {
        f"{sample['slug']}.{suffix}": HERE / "results" / f"{sample['slug']}.{suffix}"
        for sample in manifest["samples"] for suffix in ("json", "md")
    }
    require(all(str(path.relative_to(HERE)) in files for path in output_paths.values()),
            "missing digest for a frozen JSON or Markdown")
    return files, output_paths


def verify_preview(path, packet, source):
    text = path.read_bytes().decode("utf-8")
    label = f"#{packet['sample']['id']} Markdown"
    require(packet["source"]["sha256"] in text and packet["sample"]["target"]["signature"] in text,
            f"{label}: missing pinned identity")
    snippets = re.findall(r"(?m)^(`{3,})solidity\n(.+?)\n\1$", text, re.DOTALL)
    require(len(snippets) >= 2, f"{label}: expected entry and at least one aligned excerpt")
    source_text = source.decode("utf-8")
    require(all(snippet in source_text for _, snippet in snippets), f"{label}: altered source excerpt")
    ir = packet["ir"]
    ids = {row["id"] for field in ("frames", "effects", "conditions") for row in ir[field]}
    references = set(re.findall(r"\b(?:frame|effect|condition):\d+\b", text))
    require(references and references <= ids, f"{label}: stale IR reference")


def verify_replay(output_paths):
    with tempfile.TemporaryDirectory(prefix="semantics-218-replay-") as temp:
        output = Path(temp)
        run_demo("--output-dir", output)
        require({p.name for p in output.iterdir()} == set(output_paths), "unexpected artifact list in replay")
        for name, frozen in output_paths.items():
            require((output / name).read_bytes() == frozen.read_bytes(), f"{name}: differs after replay")


def run_probe():
    data = PROBE.replace("\n", "\r\n").encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="semantics-218-probe-") as temp:
        directory = Path(temp)
        source = directory / "LedgerProbe.sol"
        source.write_bytes(data)
        output = directory / "artifacts"
        run_demo("--source", source, "--contract", "LedgerProbe", "--signature",
                 "shift(address,uint256,bool)", "--compiler", "0.8.18", "--output-dir", output)
        packet = read_json(output / "function.json")
        require(packet["source"]["sha256"] == sha(data), "probe input digest differs")
        count = verify_spans(packet["ir"], {sha(data): data}, "LedgerProbe")
        return packet["ir"], count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="Rebuild in temporary directories and run a synthetic probe")
    args = parser.parse_args()
    manifest = read_json(HERE / "manifest.json")
    sources = verify_sources(manifest)
    files, output_paths = verify_files(manifest)
    spans = {}
    for sample in manifest["samples"]:
        packet = read_json(output_paths[f"{sample['slug']}.json"])
        spans[sample["id"]] = verify_packet(packet, sample, sources, manifest["registry_version"])
        verify_facts(sample["id"], packet["ir"])
        verify_preview(output_paths[f"{sample['slug']}.md"], packet, sources[sample["source"]["sha256"]])
    print(f"Verified {len(sources)} source identities, {len(files)} file hashes, and {sum(spans.values())} source spans: {spans}.")
    if args.replay:
        verify_replay(output_paths)
        probe, count = run_probe()
        verify_probe_facts(probe)
        print(f"Rebuilt {len(output_paths)} byte-identical artifacts; verified {count} independent probe spans.")


if __name__ == "__main__":
    main()
