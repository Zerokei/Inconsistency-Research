"""E3 external-payee evidence. Inputs are the typed AST and IR from the same build."""
from collections import defaultdict
from pathlib import Path
import sys

EX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EX / "321-source-payee-extraction"))
from extract import inspect_entry, mint_parameters, nodes, project, term
sys.path.insert(0, str(EX / "314-role-graph-local-account-index"))
from local_accounts import Projection
from semantics import both, either, eq, path


def span(file, node):
    start, length, _ = map(int, node["src"].split(":"))
    return file, start, start + length


def position(loc):
    return (loc[0], loc[3], loc[4]) if loc else None


def extract_bindings(units):
    locations, decl = {}, {}
    for file, unit in units.items():
        for node in nodes(unit["ast"]):
            locations[node["id"]] = span(file, node)
        for node in nodes(project(unit["ast"])):
            decl[node["id"]] = node
    index = defaultdict(list)
    for fn in decl.values():
        if (fn.get("nodeType") != "FunctionDefinition" or fn.get("kind") != "function"
                or not fn.get("body") or fn.get("visibility") not in ("public", "external")):
            continue
        for hit in inspect_entry(fn, decl):
            proof = dict(shape=hit["shape"], credit=locations[hit["credit"]],
                         payments=[locations[i] for i in hit["payments"]],
                         uses=[locations[i] for i in hit.get("uses", [])])
            if "helper" in hit:
                helper = decl[hit["helper"]]
                statements = helper["body"]["statements"]
                # Tie the effect to the exact ledger increment recognized by 321,
                # including the dynamically selected implementation of the helper.
                payment, = hit["payments"]
                call = decl[payment]["expression"]["arguments"][0]
                payee = term(call["arguments"][1], {}, decl)
                asset = term(call["expression"]["expression"], {}, decl)
                if payee[0] != "state" or asset[0] != "state":
                    continue
                proof.update(payee_state=payee[1], asset_state=asset[1])
                pair = mint_parameters(helper, decl)
                for a, b in zip(statements, statements[1:]):
                    local = dict(helper, body={"statements": [a, b]})
                    if mint_parameters(local, decl) == pair:
                        proof.update(helper=locations[helper["id"]], write=locations[a["id"]])
                        break
                else:
                    continue
            index[locations[fn["id"]]].append(proof)
    return index


class AutoFunding(Projection):
    def __init__(self, ir, entry, state, bindings):
        super().__init__(ir, entry, state)
        self.payee_edges = defaultdict(list)
        entry_span = position(self.frames[1]["def"])
        for cert in bindings.get(entry_span, ()):
            self.bind(cert)

    def frame_at(self, site, signature=None):
        matches = [(i, f) for i, f in enumerate(self.frames) if f and f["p"] == 1
                   and inside(f.get("line"), site) and (signature is None or f["n"] == signature)]
        return matches[0] if len(matches) == 1 else (None, None)

    def bind(self, cert):
        payments, guards = [], []
        for site in cert["payments"]:
            frame, call = self.frame_at(site, "transferFrom(address,address,uint256)")
            if call is None:
                return
            pulls = [p for p in self.pulls if p["f"] == frame and p["k"] == "asset_transfer_intent"
                     and p.get("family") == "erc20" and inside(p["at"],site)
                     and call["args"] == [p["from"], p["to"], p["amount"]] and call["recv"] == p["asset"]
                     and self.val(p["from"]) == "U"]
            if len(pulls) != 1:
                return
            pay, = pulls
            payments.append(pay)
            guards.extend(pay["c"])
        if cert["shape"] == "checked_conversion":
            frame, helper = self.frame_at(cert["credit"])
            if not helper or helper["k"] != "internal" or position(helper["def"]) != cert["helper"]:
                return
            pay, = payments
            if (self.val(pay["to"]) != f"R{cert['payee_state']}" or
                    self.val(pay["asset"]) != f"R{cert['asset_state']}"):
                return
            checked = [i for i in helper["start"] if self.ir["conds"][i]["k"] == "require"
                       and self.ir["conds"][i]["yes"] and self.ir["conds"][i]["v"] == pay["return_value"]
                       and inside(self.ir["conds"][i]["at"], cert["payments"][0])]
            if not checked:
                return
            guards.extend(checked)
            effects = [e for e in self.effects if e["f"] == frame and inside(e["at"], cert["write"])
                       and (e["k"] == "issuance" or (e["k"] == "state_write" and e.get("op") == "add"))]
        elif cert["shape"] == "paired_pool_intent":
            for pay, use_site in zip(payments, cert["uses"], strict=True):
                _, use = self.frame_at(use_site, "mint(address)")
                if not use or use["recv"] != pay["to"] or self.val(use["args"][0]) != "S":
                    return
                guards.extend(use["start"])
            if payments[0]["to"] == payments[1]["to"] or payments[0]["asset"] != payments[1]["asset"]:
                return
            frame, _ = self.frame_at(cert["credit"], "mint(address,uint256)")
            effects = [e for e in self.effects if e["f"] == frame and e["k"] == "mint_call_intent"
                       and inside(e["at"],cert["credit"]) and self.val(e["receiver"]) == "U"]
        else:
            return
        for effect in effects:
            if all(p["i"] < effect["i"] for p in payments):
                self.payee_edges[effect["i"]].append((tuple(p["i"] for p in payments), tuple(sorted(set(guards)))))

    def funding(self, amount, beneficiary, effect):
        options = [both(path(p["c"]), eq(self.val(p["from"]), "U"), eq(self.val(p.get("to")), "S"))
                   for p in self.pulls if p["k"] == "asset_transfer_intent" and p["i"] < effect["i"]]
        if beneficiary == "U":
            options.extend(path(guards) for _, guards in self.payee_edges.get(effect["i"], ()))
        return either(*options)


def inside(loc, site):
    return bool(loc and loc[0] == site[0] and site[1] <= loc[3] <= loc[4] <= site[2])
