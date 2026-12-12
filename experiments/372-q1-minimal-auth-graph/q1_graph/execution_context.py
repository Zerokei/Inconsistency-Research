"""Compile one explicitly declared path. No entry discovery or contract execution."""

from copy import deepcopy
from itertools import combinations
import re

from .schema import Constraint


_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_FIELDS = {
    "src",
    "dst",
    "account",
    "owner",
    "spender",
    "grantee",
    "operator",
    "signer",
    "creator",
    "signed_caller",
    "signed_recipient",
    "signed_payee",
    "committed_recipient",
    "committed_payee",
}
_APPROVAL = {"allowance_spend", "nft_approval", "delegation"}
_TERMS = {"signature", "onchain_commitment"}


def ident(value):
    if not isinstance(value, str) or not _IDENT.fullmatch(value):
        raise ValueError(f"invalid identifier: {value!r}")
    return value


def fields(value, required, optional=()):
    if not isinstance(value, dict) or required - value.keys() or value.keys() - required - set(optional):
        raise ValueError(f"expected {sorted(required)}, optional {sorted(optional)}: {value!r}")


def table(value):
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    return value


def rows(value):
    if not isinstance(value, list):
        raise ValueError("expected an array")
    return value


def eq(a, b):
    return {"op": "eq", "lhs": a, "rhs": b}


def flag(name, expected=True):
    return {"op": "flag", "name": name, "expected": expected}


class PathContext:
    def __init__(self, case):
        self.ctx = deepcopy(case["execution_context"])
        fields(self.ctx, {"deployment", "frames", "origins"})
        self.caller = ident(case.get("caller", "U"))
        self.contracts = {ident(c) for c in rows(case.get("contracts", ["S"]))}
        self.parties = self.contracts | {self.caller} | {ident(u) for u in rows(case.get("users", []))}
        self.frames = {}
        self.bindings = []
        self.reads = {}
        self.targets = {}
        self.owners = {}
        self.deployment = table(self.ctx["deployment"])
        self._bind_deployment(self.deployment)
        self._bind_frames()

    def _bind_deployment(self, deployment):
        fields(deployment, set(), {"addresses", "flags", "lists"})
        for kind, data in deployment.items():
            for name, item in table(data).items():
                owner, sep, member = name.partition(".")
                if owner not in self.contracts or not sep:
                    raise ValueError(f"deployment key requires a contract instance: {name}")
                ident(member)
                if sum(name in group for group in deployment.values()) != 1:
                    raise ValueError(f"duplicate deployment key {name}")
                if kind == "lists":
                    fields(item, {"members", "closed", "source_ref"})
                    if type(item["closed"]) is not bool:
                        raise ValueError("closed must be boolean")
                    for party, value in table(item["members"]).items():
                        if party not in self.parties or (value is not None and type(value) is not bool):
                            raise ValueError("membership requires a declared party and true, false or null")
                    for (a, v), (b, w) in combinations(item["members"].items(), 2):
                        if v is not None and w is not None and v != w:
                            self.bindings.append(
                                (None, {"op": "neq", "lhs": a, "rhs": b}, item["source_ref"])
                            )
                else:
                    fields(item, {"value", "source_ref"})
                    value = item["value"]
                    if kind == "addresses" and value is not None and value not in self.parties:
                        raise ValueError(f"unregistered address value: {value}")
                    if kind == "flags" and value is not None and type(value) is not bool:
                        raise ValueError("flag must be true, false or null")
                    if value is not None:
                        c = eq("$" + name, value) if kind == "addresses" else flag("$" + name, value)
                        self.bindings.append((None, c, item["source_ref"]))
                if not isinstance(item["source_ref"], str) or not item["source_ref"].strip():
                    raise ValueError("deployment read needs a source_ref")

    def _bind_frames(self):
        stack = []
        for i, f in enumerate(rows(self.ctx["frames"])):
            fields(f, {"id", "kind", "target", "source_ref"}, {"parent", "args"})
            key = ident(f["id"])
            if key in self.frames:
                raise ValueError(f"duplicate frame {key}")
            if not isinstance(f["source_ref"], str) or not f["source_ref"].strip():
                raise ValueError("frame requires a source_ref")
            parent = f.get("parent")
            if i == 0:
                if parent is not None or f["kind"] != "ENTRY":
                    raise ValueError("first frame must be ENTRY")
            elif parent not in stack or f["kind"] not in {"CALL", "DELEGATECALL"}:
                raise ValueError("child frame requires an active parent and a call kind")
            if parent is not None:
                del stack[stack.index(parent) + 1 :]
            stack.append(key)
            target = self.address(f["target"], parent)
            if target not in self.contracts:
                raise ValueError(f"unresolved code instance for frame {key}")
            sender = self.caller if i == 0 else self.frames[parent]["this"]
            this = target
            if f["kind"] == "DELEGATECALL":
                sender = self.frames[parent]["sender"]
                this = self.frames[parent]["this"]
            env = {"sender": sender, "this": this}
            for formal, actual in table(f.get("args", {})).items():
                if ident(formal) in env:
                    raise ValueError(f"reserved frame symbol: {formal}")
                env[formal] = self.address(actual, parent)
            self.frames[key] = env
            for name, value in env.items():
                self.bindings.append((key, eq(f"{key}.{name}", value), f["source_ref"]))
            f.update(code=target, storage=this, sender=sender)
        if not self.frames:
            raise ValueError("missing entry frame")

    def address(self, symbol, frame):
        if not isinstance(symbol, str):
            raise ValueError("address expression must be a string")
        if symbol.startswith("@") and frame in self.frames:
            name = symbol[1:]
            if name in self.frames[frame]:
                return self.frames[frame][name]
        if symbol.startswith("$"):
            item = self.deployment.get("addresses", {}).get(symbol[1:])
            if item is not None:
                return item["value"] or symbol
        if symbol in self.parties:
            return symbol
        raise ValueError(f"unknown address {symbol!r} in {frame}")

    def condition(self, expr, frame):
        op = expr.get("op") if isinstance(expr, dict) else None
        expected_fields = {
            "eq": {"lhs", "rhs"},
            "neq": {"lhs", "rhs"},
            "and": {"clauses"},
            "or": {"clauses"},
            "not": {"clause"},
            "flag": {"name"},
            "member": {"list", "key"},
        }
        if op not in expected_fields:
            raise ValueError(f"unknown condition {op!r}")
        fields(expr, {"op"} | expected_fields[op], {"expected"} if op == "flag" else set())
        if op in {"eq", "neq"}:
            return {"op": op, **{k: self.address(expr[k], frame) for k in ("lhs", "rhs")}}
        if op in {"and", "or"}:
            return {"op": op, "clauses": [self.condition(c, frame) for c in rows(expr["clauses"])]}
        if op == "not":
            return {"op": "not", "clause": self.condition(expr["clause"], frame)}
        if op == "flag":
            name = expr["name"]
            if name.startswith("$"):
                if name[1:] not in self.deployment.get("flags", {}):
                    raise ValueError(f"unknown scalar read {name}")
            else:
                name = f"{frame}.{ident(name)}"
            return flag(name, expr.get("expected", True))
        if op == "member":
            name = expr["list"]
            item = self.deployment.get("lists", {}).get(name)
            if item is None:
                raise ValueError(f"unknown list {name}")
            party = self.address(expr["key"], frame)
            members = item["members"]
            alternatives = [eq(party, p) for p, value in members.items() if value is True]
            unknown_keys = [eq(party, p) for p, value in members.items() if value is None]
            if not item["closed"] or unknown_keys:
                atom = self.reads.setdefault((name, party), f"member({name},{party})")
                unknown = [flag(atom)]
                unknown.extend(
                    {"op": "neq", "lhs": party, "rhs": p}
                    for p, value in members.items()
                    if value is not None
                )
                if item["closed"]:
                    unknown.append({"op": "or", "clauses": unknown_keys})
                alternatives.append({"op": "and", "clauses": unknown})
            return {"op": "or", "clauses": alternatives}
        raise ValueError(f"invalid context condition {expr!r}")

    def asset(self, asset):
        if asset == "ETH":
            return asset
        match = re.fullmatch(r"(ERC20|LEDGER|NFT|NFT_ALL)\(([\w]+)(?:,\s*([\w]+))?\)", asset)
        if not match or match[2] not in self.contracts:
            raise ValueError(f"asset requires a deployed instance: {asset}")
        kind, instance, key = match.groups()
        if bool(key) != (kind in {"LEDGER", "NFT"}):
            raise ValueError(f"invalid asset key: {asset}")
        return f"{kind}({instance}, {key})" if key else f"{kind}({instance})"

    def origin(self, origin):
        fields(origin, {"frame", "source_ref"}, {"target", "domain", "counter_edge_paths"})
        if (
            origin["frame"] not in self.frames
            or not isinstance(origin["source_ref"], str)
            or not origin["source_ref"].strip()
        ):
            raise ValueError("origin requires an existing frame and source_ref")
        return origin["frame"]

    def compile(self, case):
        origins = self.ctx["origins"]
        fields(origins, {"facts", "constraints"})
        facts = deepcopy(rows(case["facts"]))
        constraints = []
        for name, seq in (("facts", facts), ("constraints", case.get("path_constraints", []))):
            if len(rows(origins[name])) != len(rows(seq)):
                raise ValueError(f"one {name} origin is required for every item")
        money = set()
        for i, (fact, origin) in enumerate(zip(facts, origins["facts"])):
            frame = self.origin(origin)
            kind = fact["kind"]
            if "source_ref" in fact and fact["source_ref"] != origin["source_ref"]:
                raise ValueError("conflicting fact and origin source references")
            fact["source_ref"] = origin["source_ref"]
            id_key = "evidence_id" if kind in _TERMS else "edge_id"
            key = f"{frame}.{ident(fact.get(id_key, f'fact{i}'))}"
            if kind != "external_permit":
                if key in self.owners:
                    raise ValueError(f"duplicate scoped ID {key}")
                fact[id_key] = key
                self.owners[key] = origin
            this = self.frames[frame]["this"]
            if kind in {"balance_deduct", "burn", "custody_deduct", "eth_payable_in"}:
                fact.setdefault("dst", this)
            if kind in {"contract_transfer", "contract_eth_send", "mint", "balance_credit"}:
                fact.setdefault("src", this)
            if kind == "eth_payable_in":
                if self.frames[frame]["this"] != fact["dst"] and fact["dst"] != "@this":
                    raise ValueError("native value must enter the current instance")
                frame_kind = next(f["kind"] for f in self.ctx["frames"] if f["id"] == frame)
                if frame_kind == "DELEGATECALL":
                    raise ValueError("delegatecall observes existing msg.value without a new payment")
                fact["src"] = self.frames[frame]["sender"]
            if kind == "external_permit":
                fact.setdefault("spender", this)
            for k in _FIELDS.intersection(fact):
                if fact[k] is not None:
                    fact[k] = self.address(fact[k], frame)
                    if fact[k].startswith("$"):
                        raise ValueError(
                            "unresolved address in effect; supply a typed party or record incomplete"
                        )
            if kind in {"nft_transfer_from", "nft_approval"}:
                if fact.get("collection") not in self.contracts:
                    raise ValueError("NFT collection requires a deployed instance")
                if fact.get("token_id") is None and not fact.get("is_for_all"):
                    raise ValueError("missing NFT token ID")
                if not fact.get("is_for_all"):
                    ident_token = str(fact.get("token_id", ""))
                    if not re.fullmatch(r"\w+", ident_token):
                        raise ValueError("supply a concrete token_id or scoped ID symbol")
            elif kind == "delegation":
                fact["scope"] = self.asset(fact["scope"])
            elif kind not in _TERMS | {"eth_payable_in", "contract_eth_send"}:
                fact["asset"] = self.asset(fact["asset"])
                if fact["asset"].startswith("NFT_ALL("):
                    raise ValueError("a money or allowance event requires an individual resource")
                if fact["asset"].startswith("LEDGER(") and not fact["asset"].startswith(f"LEDGER({this}, "):
                    raise ValueError("ledger key belongs to a different storage instance")
            for prefix in ("signed", "committed"):
                assets = prefix + "_assets"
                if assets in fact:
                    fact[assets] = [self.asset(a) for a in rows(fact[assets])]
                price = prefix + "_price_asset"
                if fact.get(price) is not None:
                    fact[price] = self.asset(fact[price])
            if kind in _TERMS | _APPROVAL:
                self.targets[key] = origin["target"]
                if any(fact.get(prefix + "_price_asset") for prefix in ("signed", "committed")):
                    paths = rows(origin.get("counter_edge_paths"))
                    if not paths or any(len(rows(path)) not in (1, 2) for path in paths):
                        raise ValueError("price evidence requires explicit one- or two-leg payment paths")
                if kind in _TERMS and origin.get("domain") != this:
                    raise ValueError("shield domain must match the verifying frame storage instance")
            elif kind != "external_permit":
                money.add(key)
            fact["guard"] = [self.condition(c, frame) for c in rows(fact.get("guard", []))]
        self._validate_targets(money)
        for c, o in zip(case.get("path_constraints", []), origins["constraints"]):
            constraints.append(dict(self.condition(c, self.origin(o)), source_ref=o["source_ref"]))
        # Equal keys read the same open mapping cell, also across different frames.
        for (a, x), (b, y) in combinations(self.reads, 2):
            if a == b and x != y:
                u, v = self.reads[a, x], self.reads[b, y]
                self.bindings.append(
                    (
                        None,
                        {
                            "op": "or",
                            "clauses": [
                                {"op": "neq", "lhs": x, "rhs": y},
                                {"op": "and", "clauses": [flag(u), flag(v)]},
                                {"op": "and", "clauses": [flag(u, False), flag(v, False)]},
                            ],
                        },
                        self.deployment["lists"][a]["source_ref"],
                    )
                )
        for frame, c, ref in self.bindings:
            constraints.append(dict(c, source_ref=ref))
        self.ctx["compiled_origins"] = dict(
            items=self.owners,
            constraints=[
                *origins["constraints"],
                *({"frame": f, "source_ref": ref} for f, _, ref in self.bindings),
            ],
        )
        for c in constraints:
            Constraint.from_dict(c)
        return dict(case, facts=facts, path_constraints=constraints, execution_context=self.ctx)

    def _validate_targets(self, money):
        if any(t not in money for t in self.targets.values()):
            raise ValueError("scoped authorization requires an existing target money edge")
        for origin in self.owners.values():
            for path in origin.get("counter_edge_paths", []):
                if any(edge not in money or edge == origin["target"] for edge in path):
                    raise ValueError("invalid settlement edge reference")


def prepare(case):
    if "execution_context" not in case:
        return case, None
    try:
        context = PathContext(case)
        return context.compile(case), context
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"invalid execution_context: {exc}") from exc
