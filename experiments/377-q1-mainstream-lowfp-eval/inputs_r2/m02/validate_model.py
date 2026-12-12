"""Check model structure and evidence locations without importing a solver."""

import argparse
import json
import re
import runpy
from pathlib import Path


def need(condition, message):
    if not condition:
        raise ValueError(message)


def input_file(root, name):
    relative = Path(name)
    need(not relative.is_absolute() and ".." not in relative.parts, f"invalid input path: {name}")
    path = (root / relative).resolve()
    need(path.is_relative_to(root) and path.is_file(), f"missing input: {name}")
    return path


def source(root, reference, lengths):
    need(isinstance(reference, str), f"source_ref must be a source location, got {reference!r}")
    name, _, span = reference.rpartition(":")
    match = re.fullmatch(r"L?(\d+)(?:[-–]L?(\d+))?", span)
    need(name.endswith(".sol") and match, f"invalid source reference: {reference}")
    if name not in lengths:
        lengths[name] = len(input_file(root, name).read_bytes().splitlines())
    start, end = int(match[1]), int(match[2] or match[1])
    need(1 <= start <= end <= lengths[name], f"invalid span: {reference}")


def state_source(root, reference):
    need(isinstance(reference, str) and reference.strip(), "deployment source_ref must be a location")
    name, sep, pointer = reference.partition("#")
    path = input_file(root, name)
    if sep and pointer:
        need(pointer.startswith("/"), f"invalid JSON pointer: {reference}")
        value = json.loads(path.read_text())
        for part in pointer[1:].split("/"):
            key = part.replace("~1", "/").replace("~0", "~")
            if isinstance(value, list):
                need(re.fullmatch(r"0|[1-9]\d*", key), f"invalid array index: {reference}")
                value = value[int(key)]
            else:
                need(isinstance(value, dict), f"invalid state location: {reference}")
                value = value[key]


# Field lists mirror the declarative context and the public add_* interfaces.
DEBITS = {"balance_deduct", "burn", "custody_deduct"}
CONTRACT_OUT = {"contract_transfer", "contract_eth_send", "balance_credit", "mint"}
APPROVAL = {"allowance_spend", "nft_approval", "delegation"}
TERMS = {"signature", "onchain_commitment"}
NFT = {"nft_transfer_from", "nft_approval"}
FACT_FIELDS = {
    **{kind: ("account asset", "dst amount satisfies_price") for kind in DEBITS},
    "transfer_from": ("src dst asset", "amount satisfies_price"),
    "nft_transfer_from": ("src dst collection token_id", ""),
    "eth_payable_in": ("", "src dst amount satisfies_price"),
    "contract_transfer": ("dst asset", "src amount satisfies_price"),
    "contract_eth_send": ("dst", "src amount satisfies_price"),
    "mint": ("dst asset", "src amount"),
    "balance_credit": ("dst asset", "src amount satisfies_price"),
    "delegation": ("owner grantee scope use_proof", "amount"),
    "allowance_spend": ("owner spender asset", "amount enforced consumed"),
    "nft_approval": ("owner operator collection", "token_id is_for_all enforced"),
    "external_permit": ("owner asset", "spender amount"),
    "signature": ("signer", "enforced min_valid_signers non_zero_signer signed_assets signed_caller "
                            "signed_recipient signed_price_asset signed_price_amount signed_payee"),
    "onchain_commitment": ("creator", "creator_authentic active_checked committed_assets "
                                      "committed_recipient committed_price_asset committed_price_amount committed_payee"),
}
ADDRESS = set("src dst account owner grantee spender operator signer creator signed_caller signed_recipient "
              "signed_payee committed_recipient committed_payee".split())
BOOLEAN = set("enforced consumed is_for_all non_zero_signer creator_authentic active_checked".split())
CONDITIONS = {"eq": "lhs rhs", "neq": "lhs rhs", "and": "clauses", "or": "clauses",
              "not": "clause", "flag": "name", "member": "list key"}


def array(value, at):
    need(isinstance(value, list), f"{at}: expected an array")
    return value


def mapping(value, at):
    need(isinstance(value, dict), f"{at}: expected an object")
    return value


def fields(obj, required, optional, at):
    keys = mapping(obj, at).keys()
    missing = set(required.split()) - keys
    extra = keys - set((required + " " + optional).split())
    need(not missing, f"{at}: missing {sorted(missing)}")
    need(not extra, f"{at}: unknown fields {sorted(extra)}")


def ident(value, at):
    need(isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value),
         f"{at}: invalid identifier {value!r}")
    return value


class Context:
    def __init__(self, item):
        self.caller = ident(item.get("caller", "U"), "caller")
        self.contracts = {ident(v, "contracts") for v in array(item.get("contracts", ["S"]), "contracts")}
        people = {ident(v, "users") for v in array(item.get("users", []), "users")} | {self.caller}
        need(not self.contracts & people, "contracts: party also declared as a person")
        self.parties = people | self.contracts
        self.env = {}
        self.kind = {}

    def bind_deployment(self, root, deployment):
        self.deployment = deployment
        fields(deployment, "", "addresses flags lists", "deployment")
        seen = set()
        for group, records in deployment.items():
            for key, record in mapping(records, group).items():
                at = f"deployment.{group}.{key}"
                owner, _, name = key.partition(".")
                need(owner in self.contracts and key not in seen, f"{at}: unknown instance or duplicate key")
                ident(name, at)
                seen.add(key)
                if group == "lists":
                    fields(record, "closed members source_ref", "", at)
                    need(type(record["closed"]) is bool, f"{at}.closed: expected boolean")
                    for party, value in mapping(record["members"], at + ".members").items():
                        need(party in self.parties and (value is None or type(value) is bool),
                             f"{at}.members.{party}: expected declared party with boolean or null value")
                else:
                    fields(record, "value source_ref", "", at)
                    value = record["value"]
                    if value is not None:
                        if group == "addresses":
                            need(isinstance(value, str) and value in self.parties, f"{at}.value: undeclared party")
                        else:
                            need(type(value) is bool, f"{at}.value: expected boolean or null")
                state_source(root, record["source_ref"])

    def address(self, value, frame, at):
        need(isinstance(value, str), f"{at}: expected address symbol, got {value!r}")
        if value in self.parties:
            return value
        if value.startswith("@") and value[1:] in self.env.get(frame, {}):
            return self.env[frame][value[1:]]
        if value.startswith("$") and value[1:] in self.deployment.get("addresses", {}):
            return self.deployment["addresses"][value[1:]]["value"] or value
        raise ValueError(f"{at}: undeclared address or unresolved frame reference {value!r} in {frame!r}")

    def bind_frames(self, root, frames, lengths):
        stack = []
        for i, frame in enumerate(array(frames, "frames")):
            at = f"frames[{i}]"
            fields(frame, "id kind target source_ref", "parent args", at)
            key = ident(frame["id"], at + ".id")
            kind, parent = frame["kind"], frame.get("parent")
            need(key not in self.env, f"{at}.id: duplicate frame {key}")
            if i == 0:
                need(kind == "ENTRY" and parent is None, f"{at}: invalid entry frame")
            else:
                need(kind in ("CALL", "DELEGATECALL") and parent in stack, f"{at}: inactive parent or invalid call")
                del stack[stack.index(parent) + 1:]
            target = self.address(frame["target"], parent, at + ".target")
            need(target in self.contracts, f"{at}.target: expected a resolved contract instance, got {target}")
            parent_env = self.env.get(parent, {})
            env = {"sender": parent_env.get("this", self.caller), "this": target}
            if kind == "DELEGATECALL":
                env.update(sender=parent_env["sender"], this=parent_env["this"])
            for name, value in mapping(frame.get("args", {}), at + ".args").items():
                loc = f"{at}.args.{name}"
                ident(name, loc)
                need(name not in env, f"{loc}: reserved formal")
                env[name] = self.address(value, parent, loc)
            self.env[key], self.kind[key] = env, kind
            stack.append(key)
            source(root, frame["source_ref"], lengths)
        need(stack, "frames: missing entry frame")

    def condition(self, expr, frame, at):
        op = mapping(expr, at).get("op")
        need(isinstance(op, str) and op in CONDITIONS, f"{at}.op: unknown condition {op!r}")
        fields(expr, "op " + CONDITIONS[op], "expected" if op == "flag" else "", at)
        if op in ("eq", "neq"):
            for side in ("lhs", "rhs"):
                self.address(expr[side], frame, at + "." + side)
        elif op == "flag":
            name = expr["name"]
            if isinstance(name, str) and name.startswith("$"):
                need(name[1:] in self.deployment.get("flags", {}), f"{at}.name: unknown flag read {name}")
            else:
                ident(name, at + ".name")
            need(type(expr.get("expected", True)) is bool, f"{at}.expected: expected boolean")
        elif op == "member":
            need(isinstance(expr["list"], str) and expr["list"] in self.deployment.get("lists", {}),
                 f"{at}.list: unknown list")
            self.address(expr["key"], frame, at + ".key")
        elif op == "not":
            self.condition(expr["clause"], frame, at + ".clause")
        else:
            for i, child in enumerate(array(expr["clauses"], at + ".clauses")):
                self.condition(child, frame, f"{at}.clauses[{i}]")

    def asset(self, value, at, storage=None):
        if value == "ETH":
            return
        match = isinstance(value, str) and re.fullmatch(r"(ERC20|LEDGER|NFT|NFT_ALL)\((\w+)(?:,\s*(\w+))?\)", value)
        need(match, f"{at}: invalid asset syntax {value!r}")
        kind, instance, key = match.groups()
        need(instance in self.contracts and bool(key) == (kind in ("LEDGER", "NFT")),
             f"{at}: invalid instance or resource key in {value!r}")
        if storage is not None:
            need(kind != "NFT_ALL", f"{at}: individual resource required")
            need(kind != "LEDGER" or instance == storage, f"{at}: ledger belongs to another storage instance")

    def fact(self, fact, frame, index):
        at = f"facts[{index}]"
        kind = mapping(fact, at).get("kind")
        need(isinstance(kind, str) and kind in FACT_FIELDS, f"{at}.kind: unknown fact {kind!r}")
        required, optional = FACT_FIELDS[kind]
        key_field = "evidence_id" if kind in TERMS else "edge_id"
        if kind != "external_permit":
            optional += " " + key_field
        fields(fact, "kind " + required, optional + " guard source_ref", at)
        key = ident(fact.get(key_field, f"fact{index}"), at + "." + key_field)
        this = self.env[frame]["this"]
        parties = {}
        for field in ADDRESS.intersection(fact):
            if fact[field] is None and field.startswith(("signed_", "committed_")):
                continue
            party = self.address(fact[field], frame, at + "." + field)
            need(party in self.parties, f"{at}.{field}: unresolved effect address {party}")
            parties[field] = party
        if kind in APPROVAL:
            need(parties["owner"] not in self.contracts, f"{at}.owner: expected a person")
        if kind in DEBITS:
            need(parties.get("dst", this) in self.contracts, f"{at}.dst: expected contract")
        if kind in CONTRACT_OUT:
            need(parties.get("src", this) in self.contracts, f"{at}.src: expected contract")
        if kind == "eth_payable_in":
            need(self.kind[frame] != "DELEGATECALL" and fact.get("dst", this) in (this, "@this"),
                 f"{at}: native value must enter the current instance in a non-delegate frame")
            need(parties.get("src", self.env[frame]["sender"]) == self.env[frame]["sender"],
                 f"{at}.src: native value comes from frame sender")
        for field in BOOLEAN.intersection(fact):
            need(type(fact[field]) is bool, f"{at}.{field}: expected boolean")
        if "min_valid_signers" in fact:
            need(type(fact["min_valid_signers"]) is int, f"{at}.min_valid_signers: expected integer")
        if "asset" in fact:
            self.asset(fact["asset"], at + ".asset", this)
        if kind == "delegation":
            self.asset(fact["scope"], at + ".scope")
            ident(fact["use_proof"], at + ".use_proof")
        if kind in NFT:
            collection = fact["collection"]
            need(isinstance(collection, str) and collection in self.contracts,
                 f"{at}.collection: expected declared contract instance, got {collection!r}")
            token = fact.get("token_id")
            if token is not None or not fact.get("is_for_all"):
                need(type(token) in (str, int) and re.fullmatch(r"\w+", str(token)),
                     f"{at}.token_id: expected item number or bare item symbol, got {token!r}")
        for field in ("signed_assets", "committed_assets"):
            for i, value in enumerate(array(fact.get(field, []), at + "." + field)):
                self.asset(value, f"{at}.{field}[{i}]")
        for field in ("signed_price_asset", "committed_price_asset"):
            if fact.get(field) is not None:
                self.asset(fact[field], at + "." + field)
        for field in ("amount", "satisfies_price", "signed_price_amount", "committed_price_amount"):
            if field in fact and (field == "amount" or fact[field] is not None):
                need(isinstance(fact[field], str) and fact[field].strip(), f"{at}.{field}: expected amount symbol")
        for i, guard in enumerate(array(fact.get("guard", []), at + ".guard")):
            self.condition(guard, frame, f"{at}.guard[{i}]")
        return f"{frame}.{key}"


def check_uses(root, item, ctx, proofs, lengths):
    facts = item["facts"]
    origins = item["execution_context"]["origins"]["facts"]
    calls = [(i, f, origins[i]) for i, f in enumerate(facts) if f["kind"] == "delegation"]
    need(len(calls) == len(proofs) and {f["use_proof"] for _, f, _ in calls} == proofs.keys(),
         "unbound or reused use_proofs")
    if not calls:
        return
    inspect = runpy.run_path(str(Path(__file__).with_name("use_receipt.py")))["inspect_use"]
    records = {f"{o['frame']}.{f.get('edge_id', f'fact{i}')}": (i, f, o)
               for i, (f, o) in enumerate(zip(facts, origins))}
    finite = {}
    for i, fact, origin in calls:
        at = f"facts[{i}].use_proof"
        frame = origin["frame"]
        proof = mapping(proofs[fact["use_proof"]], at)
        for section in proof.values():
            for key, value in mapping(section, at).items():
                if key in ("source_ref", "operation_ref"):
                    source(root, value, lengths)
        frame_info = next(f for f in item["execution_context"]["frames"] if f["id"] == frame)
        need(proof.get("use", {}).get("operation_ref") == frame_info["source_ref"], f"{at}: different operation")
        instance = canonical(fact["scope"]).partition("(")[2].split(",")[0].rstrip(")")
        need(instance == ctx.env[frame]["this"], f"{at}: grant belongs to a different storage frame")
        target = origin.get("target")
        need(target in records, f"{at}: unknown debit")
        index, debit, where = records[target]
        need(where["frame"] == frame, f"{at}: expected debit in this operation frame")
        owner = ctx.address(fact["owner"], frame, at)
        grantee = ctx.address(fact["grantee"], frame, at)
        need(grantee not in ctx.contracts, f"{at}: grant names an intermediary")
        op = debit["kind"]
        need(op in DEBITS | {"transfer_from", "nft_transfer_from"}, f"{at}: expected personal debit")
        need(ctx.address(debit.get("account", debit.get("src")), frame, at) == owner, f"{at}: different owner")
        asset = (f"NFT({debit['collection']}, {debit['token_id']})" if op == "nft_transfer_from" else debit["asset"])
        mode = inspect(proof, owner=owner, grantee=grantee, amount=fact.get("amount"),
                       scope=canonical(fact["scope"]), asset=canonical(asset), target=target, action=op.upper(),
                       debit_amount=debit.get("amount", "1" if op == "nft_transfer_from" else "pos"),
                       debit_ref=where["source_ref"], check_ref=origin["source_ref"],
                       guard_flags={c["name"] for c in fact.get("guard", [])
                                    if c["op"] == "flag" and c.get("expected", True)})
        grant = proof["grant"]
        if mode == "finite":
            cell = (grant["cell"], owner, grantee, grant["version"])
            need(finite.setdefault(cell, target) == target, f"{at}: reused subtraction")
        if "item" in proof:
            instance = canonical(fact["scope"]).partition("(")[2].split(",")[0].rstrip(")")
            token = proof["item"]["item"]
            for earlier in facts[:index]:
                if earlier["kind"] == "nft_transfer_from":
                    need((earlier["collection"], str(earlier["token_id"])) != (instance, token),
                         f"{at}: ownership changed before use")
                if earlier["kind"] == "burn":
                    need(canonical(earlier["asset"]) != f"NFT({instance}, {token})",
                         f"{at}: ownership changed before use")


def canonical(asset):
    return re.sub(r",\s*", ", ", asset)


def check_path(root, item, lengths):
    need(item.get("caller_code_domain", "either") in ("code", "no_code", "either"), "invalid caller_code_domain")
    need(not {"verified_uses", "verified_use_ids"}.intersection(item), "external record in path data")
    uses = mapping(item.get("use_proofs", {}), "use_proofs")
    status = item["extraction_status"]
    need(status in ("completed", "incomplete"), "unknown extraction status")
    if status == "incomplete":
        need(isinstance(item.get("notes"), str) and item["notes"].strip(), "describe missing evidence")
    if "execution_context" in item:
        missing = {"caller", "users", "contracts", "facts", "path_constraints"} - item.keys()
        need(not missing, f"missing path declarations: {sorted(missing)}")
    ctx = Context(item)
    facts = array(item["facts"], "facts")
    constraints = array(item.get("path_constraints", []), "path_constraints")
    receipts = mapping(item.get("custody_receipts", {}), "custody_receipts")
    raw_graph = {"edges", "money_edges", "auth_edges", "shields", "edge_shields"}.intersection(item)
    need(not raw_graph, f"encode {sorted(raw_graph)} as facts with origins")
    if status == "incomplete" and "execution_context" not in item:
        need(not facts and not constraints and not receipts and not uses, "unlocated facts, guards or receipts")
        return

    data = item["execution_context"]
    fields(data, "frames deployment origins", "", "execution_context")
    ctx.bind_deployment(root, data["deployment"])
    ctx.bind_frames(root, data["frames"], lengths)
    origins = data["origins"]
    fields(origins, "facts constraints", "", "origins")
    money, records, links = set(), {}, []
    for group, values in (("facts", facts), ("constraints", constraints)):
        entries = array(origins[group], "origins." + group)
        need(len(entries) == len(values), f"origins.{group}: one origin per item required")
        for i, (value, origin) in enumerate(zip(values, entries)):
            at = f"origins.{group}[{i}]"
            optional = ""
            mapping(value, f"{group}[{i}]")
            kind = value.get("kind") if group == "facts" else None
            if group == "facts":
                need(isinstance(kind, str), f"facts[{i}].kind: expected a fact name")
            if kind in TERMS:
                optional = "domain target counter_edge_paths"
            elif kind in APPROVAL:
                optional = "target"
            fields(origin, "frame source_ref", optional, at)
            frame, ref = origin["frame"], origin["source_ref"]
            need(isinstance(frame, str) and frame in ctx.env, f"{at}.frame: unknown frame {frame!r}")
            source(root, ref, lengths)
            if group == "constraints":
                ctx.condition(value, frame, f"path_constraints[{i}]")
                continue
            need(value.get("source_ref", ref) == ref, f"{at}.source_ref: conflicting locations")
            key = ctx.fact(value, frame, i)
            if kind == "external_permit":
                continue
            need(key not in records, f"facts[{i}]: duplicate scoped ID {key}")
            records[key] = (kind, ref)
            if kind not in TERMS | APPROVAL:
                if value.get("amount") != "0":
                    money.add(key)
                continue
            if kind in TERMS:
                need(origin.get("domain") == ctx.env[frame]["this"], f"{at}.domain: expected verifying frame storage")
            paths = array(origin.get("counter_edge_paths", []), at + ".counter_edge_paths")
            if value.get("signed_price_asset") or value.get("committed_price_asset"):
                need(paths, f"{at}.counter_edge_paths: priced terms need an explicit payment path")
            links.append((at, origin.get("target"), paths))

    check_uses(root, item, ctx, uses, lengths)
    for at, target, paths in links:
        need(isinstance(target, str) and target in money, f"{at}.target: expected scoped money edge, got {target!r}")
        for i, path in enumerate(paths):
            loc = f"{at}.counter_edge_paths[{i}]"
            need(1 <= len(array(path, loc)) <= 2, f"{loc}: expected one or two payment legs")
            for edge in path:
                need(isinstance(edge, str) and edge in money and edge != target,
                     f"{loc}: invalid payment edge {edge!r}")
    roles = {"public_trigger": "onchain_commitment", "erc721_custody_debit": "custody_deduct",
             "erc721_delivery": "nft_transfer_from"}
    for key, receipt in receipts.items():
        at = f"custody_receipts.{key}"
        fields(receipt, "role source_ref occurrence", "", at)
        role = receipt["role"]
        need(isinstance(role, str) and role in roles, f"{at}.role: unknown receipt role")
        need(records.get(key) == (roles[role], receipt["source_ref"]), f"{at}: unbound custody evidence")
        need(isinstance(receipt["occurrence"], str) and receipt["occurrence"].strip(), f"{at}: missing occurrence")


def check(root, model):
    paths = array(json.loads(model.read_text())["cases"], "cases")
    need(paths, "empty path list")
    seen, lengths = set(), {}
    for i, item in enumerate(paths):
        key = mapping(item, f"cases[{i}]").get("case_id")
        need(isinstance(key, str) and key and key not in seen, f"cases[{i}].case_id: missing or duplicate path ID")
        seen.add(key)
        try:
            check_path(root.resolve(), item, lengths)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as error:
            raise ValueError(f"cases[{i}] ({key}): {error}") from error
    return len(paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    try:
        print(f"Checked {check(args.root, args.model)} paths")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        parser.exit(1, f"Invalid model: {error}\n")
