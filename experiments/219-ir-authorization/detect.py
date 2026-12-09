"""Offline authorization checks over one function-semantics/v1 packet (or raw IR)."""

import argparse
import json
import re
import sys
from pathlib import Path

DIRECT = "direct_debit"
ORDER = "delegated_payment"
CREDIT = "entitlement_credit"


def same(left, right):
    """Full symbolic identity, not just a common taint source."""
    if not left or not right:
        return False
    for value in (left, right):
        if value.get("display_truncated") or value.get("origin_precision") == "conservative":
            return False
    return all(left.get(key) == right.get(key) for key in
               ("kind", "text", "origins", "external_frame", "return_frame"))


def keys(effect):
    return [seg["key"] for seg in effect["storage"]["segments"] if seg["kind"] == "index"]


def role(effect):
    return (effect.get("ledger") or {}).get("role")


def zero(value):
    return value and value["kind"] == "literal" and value["text"] in ("0", "0x0", "0x00")


def parameter(value):
    return any(origin.startswith("parameter:") for origin in value.get("origins", []))


def anchor(row):
    ev = row.get("evidence") or row.get("callsite") or row["declaration"]["evidence"]
    return {key: ev[key] for key in ("source_sha256", "start_line", "end_line", "start_byte", "end_byte")}


def describe(value):
    if not value:
        return None
    return {key: value[key] for key in ("kind", "text", "origins", "origin_precision") if key in value}


def same_quantity(a, b):
    if same(a, b):
        return True
    if not a or not b or a.get("kind") not in ("internal_result", "external_result"):
        return False
    # The numerical value can be unknown while both writes use the very same call result.
    frame = "return_frame" if a["kind"] == "internal_result" else "external_frame"
    return bool(a.get(frame)) and all(a.get(k) == b.get(k) for k in (frame, "kind", "text", "origins", "cast_type"))


class Detector:
    def __init__(self, ir):
        if ir.get("schema") != "function-semantics/v1":
            raise ValueError("Expected function-semantics/v1 IR")
        self.ir = ir
        self.frames = {row["id"]: row for row in ir["frames"]}
        self.conditions = {row["id"]: row for row in ir["conditions"]}
        self.effects = {row["id"]: row for row in ir["effects"]}
        self.rows = {**self.frames, **self.conditions, **self.effects}
        if len(self.rows) != sum(len(ir[k]) for k in ("frames", "conditions", "effects")):
            raise ValueError("Duplicate IR record ID")
        self.entry = self.frames[ir["entry"]["frame"]]
        self.caller = self.entry["sender"]
        self.host = self.entry["execution_address"]
        self.writes = [e for e in ir["effects"] if e["kind"] == "state_write"]
        self.facts = []
        self.order = {e: n for n, e in enumerate(self.effects)}
        self.frame_order = {f: n for n, f in enumerate(self.frames)}
        self.truncated = ir["bounds"]["truncated"]
        self.guard_cache = {}

    def guards(self, ids):
        """At a merge, only predicates common to every surviving arm are mandatory."""
        out = set()
        for cid in ids:
            if cid not in self.guard_cache:
                c = self.conditions[cid]
                needed = self.guards(c["conditions"])
                if c["kind"] == "path_merge":
                    arms = [self.guards(arm) for arm in c["alternatives"]]
                    if arms:
                        needed.update(set.intersection(*arms))
                else:
                    needed.add(cid)
                self.guard_cache[cid] = needed
            out.update(self.guard_cache[cid])
        return out

    def equal_caller(self, subject, guards):
        if subject.get("kind") != "entry_parameter":
            return None
        for cid in guards:
            c = self.conditions[cid]
            p = c.get("predicate") or {}
            operands = p.get("operands", [])
            if len(operands) == 2 and ((p.get("operator") == "==" and c["holds"]) or
                                       (p.get("operator") == "!=" and not c["holds"])):
                a, b = operands
                if (same(a, subject) and same(b, self.caller)) or (same(b, subject) and same(a, self.caller)):
                    return cid
        return None

    def record(self, family, e, status, reason, roles, witnesses=()):
        if self.truncated and status in ("supported", "alert"):
            status, reason = "review", "analysis_budget_incomplete"
        frame_path = [self.frames[fid] for fid in e["path"]]
        if status == "alert" and any(f["kind"] in ("entry", "internal", "modifier", "library_internal")
                                     and "return_value" not in f for f in frame_path):
            status, reason = "review", "normal_return_unestablished"
        if status == "alert" and e.get("outcome") == "attempt_caught":
            status, reason = "review", "call_may_fail_and_be_caught"
        if e["implementation_scope"] == "conditional_compiled_body" and status == "alert":
            status, reason = "review", "external_instance_unverified"
        ids = list(dict.fromkeys([e["id"], *witnesses]))
        self.facts.append({
            "family": family, "effect": e["id"], "kind": e["kind"], "status": status,
            "reason": reason, "scope": e["implementation_scope"],
            "roles": {k: describe(v) for k, v in roles.items()},
            "path": e["path"], "conditions": e["conditions"],
            "evidence": [{"id": ref, **anchor(self.rows[ref])} for ref in ids],
        })

    def allowance_spend(self, debit, holder, guards):
        # One checked, consumed budget in the same execution, for a single debit.
        if self.ir["unresolved"]:
            return []
        for pay in reversed(self.writes):
            if pay["frame"] != debit["frame"] or self.order[pay["id"]] >= self.order[debit["id"]]:
                continue
            if role(pay) == "balance" and pay["operation"] in ("subtract", "delete", "set"):
                break
            if role(pay) != "allowance" or pay["operation"] != "subtract":
                continue
            pair = keys(pay)
            if len(pair) != 2 or not same(pair[0], holder) or not same(pair[1], self.caller):
                continue
            if not same(pay["delta"], debit.get("delta")) or not set(pay["conditions"]).issubset(debit["conditions"]):
                continue
            slot = pay["storage"]["root"]["declaration_id"]
            if any(w["id"] != pay["id"] and w["storage"]["root"]["declaration_id"] == slot for w in self.writes):
                continue
            prior = self.guards(pay["conditions"]) & guards
            for cid in sorted(prior):
                c = self.conditions[cid]
                p = c.get("predicate") or {}
                args = p.get("operands", [])
                if not c["holds"] or len(args) != 2 or p.get("operator") not in (">=", "<="):
                    continue
                available, amount = args if p["operator"] == ">=" else args[::-1]
                root = "state:" + str(pay["storage"]["root"]["declaration_id"])
                if (available["kind"] == "index" and available["text"] == pay["target"] and
                        root in available["origins"] and same(amount, debit["delta"])):
                    return [cid, pay["id"]]
        return []

    def signature_checks(self, guards):
        checks = []
        for cid in sorted(guards):
            c = self.conditions[cid]
            if not c["holds"]:
                continue
            predicate = c.get("predicate") or {}
            fn = self.frames.get(predicate.get("return_frame"))
            value = (fn.get("return_value") or {}) if fn else predicate
            if value.get("operator") != "==" or len(value.get("operands", [])) != 2:
                continue
            a, b = value["operands"]
            for recovered, signer in [(a, b), (b, a)]:
                recovery = self.frames.get(recovered.get("return_frame"))
                if not recovery:
                    continue
                declaration = recovery.get("declaration") or {}
                sig = declaration.get("signature", "")
                if (sig.startswith("recover(bytes32,") or sig.startswith("tryRecover(bytes32,")):
                    checks.append((signer, [cid, recovery["id"]]))
        return checks

    def other_authority(self, subject, guards, skip=()):
        # Even a later require or a conditional authority check may prevent commitment.
        # A positive role gate is a reason to review the role's scope, never blanket approval.
        result = []
        for cid, c in self.conditions.items():
            if cid in skip or c["kind"] not in ("require", "assert", "branch"):
                continue
            f = self.frames[c["frame"]]
            if not same(f["execution_address"], self.host):
                continue
            p = c.get("predicate") or {}
            origins = set(p.get("origins", []))
            op = p.get("operator")
            direct_caller = "sender:entry" in origins
            has_subject = bool(origins & set(subject.get("origins", [])))
            role_test = (direct_caller and p.get("kind") in ("index", "internal_result", "external_result", "unary")
                         and (c["kind"] in ("require", "assert") or
                              (cid in guards and p.get("kind") in ("index", "unary"))))
            identity_test = (direct_caller and op in ("==", "!=", "&&", "||") and
                             any(v.get("kind") == "entry_sender" for v in p.get("operands", [])))
            opaque_approval = (c["kind"] in ("require", "assert") and has_subject and
                               p.get("kind") in ("internal_result", "external_result"))
            if role_test or identity_test or opaque_approval or self.equal_caller(subject, [cid]):
                result.append(cid)
        return result

    def debit(self, e, holder, family):
        guards = self.guards(e["conditions"])
        amount = e.get("delta") if family == DIRECT else e.get("amount")
        if family == DIRECT and not amount:
            amount = {"kind": "prior_balance", "text": e["target"],
                      "origins": ["state:" + str(e["storage"]["root"]["declaration_id"]), *holder["origins"]]}
        roles = dict(caller=self.caller, payer=holder, amount=amount,
                     asset=e.get("asset") or e.get("execution_address"))
        if family == ORDER:
            roles.update(operator=e["operator"], receiver=e["to"])
        eq = self.equal_caller(holder, sorted(guards))
        if same(holder, self.caller) or eq:
            return self.record(family, e, "supported", "payer_is_initiator", roles, [eq] if eq else [])
        if family == DIRECT:
            budget = self.allowance_spend(e, holder, guards)
            if budget:
                return self.record(family, e, "supported", "checked_and_consumed_matching_allowance", roles, budget)
            partial = [w["id"] for w in self.writes if role(w) == "allowance" and
                       same(w.get("execution_address"), e.get("execution_address"))]
            if partial:
                return self.record(family, e, "review", "allowance_scope_or_consumption_unresolved", roles, partial)
        checks = self.signature_checks(guards)
        witnesses = [ref for _, refs in checks for ref in refs]
        other = self.other_authority(holder, guards, witnesses)
        if other or any(same(signer, holder) for signer, _ in checks):
            return self.record(family, e, "review", "scope_of_authority_or_instruction", roles, witnesses + other)
        if not parameter(holder) or holder.get("origin_precision") == "conservative":
            return self.record(family, e, "review", "payer_binding_uncertain", roles, witnesses)
        if family == ORDER and checks and all(s.get("kind") == "entry_parameter" and
                                              set(s["origins"]).isdisjoint(holder["origins"]) for s, _ in checks):
            roles["observed_signer"] = checks[0][0]
            return self.record(family, e, "alert", "instruction_signer_differs_in_origin_from_payer", roles, witnesses)
        if checks:
            return self.record(family, e, "review", "signer_or_signed_scope_uncertain", roles, witnesses)
        return self.record(family, e, "alert", "third_party_debit_without_matched_authority", roles)

    def is_delegated_pull(self, effect):
        if effect.get("family") != "erc20":
            return False
        decl = self.frames[effect["frame"]].get("declaration") or {}
        if decl.get("signature") in ("transferFrom(address,address,uint256)", "safeTransferFrom(address,address,uint256)"):
            return True
        if effect.get("selector") == "0x23b872dd":
            return True
        resolved = effect.get("selector_declaration_evidence") or {}
        return bool(re.match(r"function\s+transferFrom\s*\(", resolved.get("text", "")))

    def deposit_context(self, deposit):
        """Join a call only to its compatible body and its own settlement effects."""
        candidates = {f["id"]: f for f in self.frames.values()
                      if f["kind"] == "external_candidate" and f["parent"] == deposit["frame"]}
        pulls, shares = [], []
        for item in self.effects.values():
            parent = next((candidates[fid] for fid in item["path"] if fid in candidates), None)
            if not parent:
                continue
            pool = parent["execution_address"]
            if (item["kind"] == "asset_transfer_intent" and item.get("family") == "erc20" and
                    same(item["operator"], pool) and same(item["to"], pool) and
                    same(item.get("amount"), deposit.get("assets"))):
                pulls.append(item)
            if (item["kind"] == "issuance" and same(item["asset"], pool)
                    and same(item["receiver"], deposit["share_receiver"])):
                shares.append(item)
        roles = dict(asset=deposit["vault"], beneficiary=deposit["share_receiver"],
                     assets=deposit.get("assets"), shares=deposit.get("shares"))
        if len(pulls) == 1:
            roles.update(payment_asset=pulls[0]["asset"], payer=pulls[0]["from"])
        evidence = sorted(candidates) + [item["id"] for item in pulls + shares]
        return roles, evidence

    def net_payment(self, e):
        """A beneficiary is credited the measured change in the same asset and account."""
        delta = e.get("delta") or {}
        if delta.get("operator") != "-" or len(delta.get("operands", [])) != 2:
            return []
        later, earlier = [self.frames.get(v.get("external_frame")) for v in delta["operands"]]
        if not all(f and (f.get("declaration") or {}).get("signature") == "balanceOf(address)" and
                   len(f["arguments"]) == 1 and same(f["arguments"][0], self.host) and f["parent"] == e["frame"]
                   for f in (later, earlier)):
            return []
        if not same(earlier["receiver"], later["receiver"]):
            return []
        start, end = self.frame_order[earlier["id"]], self.frame_order[later["id"]]
        # Credit only a single measured settlement. Interleaving calls or spending
        # the same measured delta twice require a separate attribution proof.
        between = list(self.frames.values())[start + 1:end]
        if len(between) != 1 or sum(same(w.get("delta"), delta) for w in self.writes
                                     if w["operation"] == "add" and role(w) == "balance") != 1:
            return []
        pull = between[0]
        if ((pull.get("declaration") or {}).get("signature") != "transferFrom(address,address,uint256)" or
                pull["parent"] != e["frame"] or not same(pull["receiver"], earlier["receiver"])):
            return []
        payer, receiver, _ = pull["arguments"]
        cond = next((cid for cid in sorted(self.guards(e["conditions"])) if
                     self.conditions[cid]["holds"] and
                     (self.conditions[cid].get("predicate") or {}).get("external_frame") == pull["id"]), None)
        if same(payer, self.caller) and same(receiver, self.host) and cond:
            if all(set(f["conditions"]).issubset(e["conditions"]) for f in (earlier, pull, later)):
                return [earlier["id"], pull["id"], later["id"], cond]
        return []

    def bounded_claim(self, e, beneficiary):
        if not same(beneficiary, self.caller) or (e.get("delta") or {}).get("kind") != "literal":
            return []
        if self.ir["unresolved"] or len(self.frames) != 1 or len(self.writes) != 3:
            return []
        earlier = [w for w in self.writes if w["frame"] == e["frame"] and self.order[w["id"]] < self.order[e["id"]]
                   and set(w["conditions"]).issubset(e["conditions"])]
        for cid in sorted(self.guards(e["conditions"])):
            c = self.conditions[cid]
            p = c.get("predicate") or {}
            if c["kind"] != "require" or not c["holds"] or p.get("operator") != "&&":
                continue
            for latch in earlier:
                if latch["target_type"] != "bool" or latch["value"]["text"] != "true" or len(keys(latch)) != 1:
                    continue
                if not same(keys(latch)[0], beneficiary):
                    continue
                for pool in earlier:
                    if (pool["storage"]["segments"] or pool["operation"] != "subtract" or
                            not same(pool["delta"], e["delta"])):
                        continue
                    # IR v1 carries shallow operands here. Accept only the exact guarded,
                    # one-unit shape and both storage declaration identities.
                    if e["delta"]["text"] != "1":
                        continue
                    expected = {("!" + latch["target"], "state:" + str(latch["storage"]["root"]["declaration_id"])),
                                ("(" + pool["target"] + " > 0)", "state:" + str(pool["storage"]["root"]["declaration_id"]))}
                    if all(any(v["text"] == txt and origin in v["origins"] for v in p["operands"])
                           for txt, origin in expected):
                        return [cid, latch["id"], pool["id"]]
        return []

    def run(self):
        balance_writes = [w for w in self.writes if role(w) == "balance" and len(keys(w)) == 1]
        debits = [w for w in balance_writes if w["operation"] in ("subtract", "delete") or
                  (w["operation"] == "set" and zero(w["value"]))]
        for e in debits:
            if not zero(e.get("delta")):
                self.debit(e, keys(e)[0], DIRECT)
        linked = set()
        for e in self.effects.values():
            kind = e["kind"]
            if kind == "asset_transfer_intent" and self.is_delegated_pull(e):
                if parameter(e["from"]) or same(e["from"], self.caller):
                    if not zero(e.get("amount")):
                        self.debit(e, e["from"], ORDER)
            elif kind in ("supply_and_balance_set", "issuance"):
                linked.update(e["basis_effects"])
                amount = e.get("supply_value") or e.get("amount")
                if zero(amount):
                    continue
                reset = (kind == "supply_and_balance_set" and same(e["receiver"], self.caller)
                         and parameter(amount) and not self.conditions and not self.ir["unresolved"])
                self.record(CREDIT, e, "alert" if reset else "review",
                            "public_caller_selected_supply_reset" if reset else "issuance_basis_required",
                            dict(asset=e["asset"], beneficiary=e["receiver"], amount=amount), e["basis_effects"])
            elif kind in ("allowance_grant_intent", "allowance_write"):
                if e.get("operation") in ("subtract", "delete"):
                    continue
                amount = e.get("value") or e.get("amount")
                if zero(amount):
                    continue
                own = same(e["owner"], self.caller)
                self.record(CREDIT, e, "supported" if own else "review",
                            "holder_sets_own_allowance" if own else "allowance_grant_authority_required",
                            dict(asset=e.get("asset") or self.host, holder=e["owner"], beneficiary=e["spender"], amount=amount),
                            e.get("basis_effects", []))
            elif kind in ("share_deposit_intent", "share_mint_intent"):
                roles, proof = self.deposit_context(e)
                self.record(CREDIT, e, "review", "conditional_funding_attribution" if roles.get("payer") else
                            "beneficiary_funding_or_issuance_authority_required", roles, proof)
            elif kind == "mint_call_intent":
                self.record(CREDIT, e, "review", "beneficiary_funding_or_issuance_authority_required",
                            dict(asset=e["asset"], beneficiary=e["receiver"], amount=e.get("amount_or_token_id")))
        for e in balance_writes:
            if e["id"] in linked or e["operation"] != "add" or zero(e.get("delta")):
                continue
            holder = keys(e)[0]
            supply = [w["id"] for w in self.writes if role(w) == "supply" and w["frame"] == e["frame"] and
                      w["conditions"] == e["conditions"] and w["operation"] == "add" and same_quantity(w.get("delta"), e["delta"])]
            if not supply and any(d["storage"]["root"]["declaration_id"] == e["storage"]["root"]["declaration_id"]
                                  and d["frame"] in e["path"] and self.order[d["id"]] < self.order[e["id"]]
                                  and set(d["conditions"]).issubset(e["conditions"]) for d in debits):
                continue
            net = self.net_payment(e)
            claim = self.bounded_claim(e, holder)
            self.record(CREDIT, e, "supported" if net or claim else "review",
                        "measured_payment_from_initiator" if net else "one_time_budget_consumed" if claim
                        else "issuance_basis_required" if supply else "unpaired_credit_basis_required",
                        dict(asset=e["execution_address"], beneficiary=holder, amount=e["delta"]), net or claim or supply)
        priority = ("alert", "review", "supported")
        fallback = "review" if self.truncated else "no_match"
        summary = {family: next((s for s in priority if any(f["status"] == s and f["family"] == family
                                                           for f in self.facts)), fallback)
                   for family in (DIRECT, ORDER, CREDIT)}
        return {"schema": "ir-authorization/v1", "entry": self.ir["entry"]["signature"],
                "host": self.ir["entry"]["host"], "source_sha256": self.ir["entry"]["evidence"]["source_sha256"],
                "truncated": self.truncated, "unresolved": sorted({u["reason"] for u in self.ir["unresolved"]}),
                "families": summary, "obligations": self.facts}


def detect(packet):
    if not isinstance(packet, dict) or not isinstance(packet.get("ir", packet), dict):
        raise ValueError("Expected a function IR object")
    return Detector(packet.get("ir", packet)).run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="218 JSON packet or raw function-semantics/v1 IR; use - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text()
        print(json.dumps(detect(json.loads(raw)), ensure_ascii=False, indent=2))
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(2, f"Invalid IR input: {error}\n")
