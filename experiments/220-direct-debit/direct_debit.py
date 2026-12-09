"""Export the local holder-debit queue and review its authorization, in separate stages."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "219-ir-authorization"))
from detect import DIRECT, Detector, anchor, describe, keys, role, same


def digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def unwrap(value, detector):
    """Only an internal call's single recorded return may substitute for its result."""
    seen = set()
    while value and value.get("kind") == "internal_result":
        fid = value.get("return_frame")
        frame = detector.frames.get(fid, {})
        if fid in seen or not frame.get("return_value") or frame.get("kind") not in ("internal", "library_internal"):
            break
        seen.add(fid)
        value = frame["return_value"]
    return value


def is_zero(value):
    return bool(value and value.get("kind") == "literal" and re.fullmatch(r"(?:0+|0[xX]0+)", value["text"]))


def symbolic(value):
    refs = ("parameter_id", "declaration_id", "return_frame", "external_frame", "display_truncated", "cast_type")
    return {**describe(value), **{k: value[k] for k in refs if k in value}}


def indexed_read(value, write):
    if not value or value.get("display_truncated") or value.get("origin_precision") == "conservative":
        return False
    origins = {"state:" + str(write["storage"]["root"]["declaration_id"])}
    for key in keys(write):
        origins.update(key["origins"])
    return value["kind"] == "index" and value["text"] == write["target"] and set(value["origins"]) == origins


def deduction(write, detector):
    value = write.get("value") or {}
    if write["operation"] == "subtract":
        qty = write.get("delta")
        if qty is None and write["source_operator"] == "--":
            qty = dict(kind="literal", text="1", origins=[])
        if qty and not is_zero(qty):
            return "subtract", qty
    if write["operation"] == "delete" or (write["operation"] == "set" and is_zero(value)):
        origins = ["state:" + str(write["storage"]["root"]["declaration_id"])]
        for key in keys(write):
            origins.extend(key["origins"])
        return "clear", dict(kind="prior_balance", text=write["target"], origins=origins)
    if write["operation"] != "set":
        return None
    operands = value.get("operands", [])
    if value.get("operator") == "-" and len(operands) == 2:
        if indexed_read(unwrap(operands[0], detector), write) and not is_zero(operands[1]):
            return "subtract", operands[1]
    # v1 keeps the branch expression's kind, origins and rendered expression but
    # drops its nested operands. Preserve the conditional evidence without inventing a delta.
    alternatives = [v["value"] for v in value.get("alternatives", [])]
    if value.get("kind") == "path_choice" and any(is_zero(v) for v in alternatives):
        root = "state:" + str(write["storage"]["root"]["declaration_id"])
        if any(v["kind"] == "binary" and root in v["origins"] and
               v["text"].startswith("(" + write["target"] + " - ") for v in alternatives):
            return "conditional_decrease", dict(kind="unknown", text="branch_dependent_delta", origins=value["origins"])
    return None


def queue(ir):
    detector = Detector(ir)
    profile = ir.get("debit_profile")
    entry = ir["entry"]
    result = dict(schema="direct-debit-queue/v1", ir_sha256=digest(ir),
                  entry=dict(host=entry["host"], signature=entry["signature"], source=anchor(entry)),
                  ledger_scope="host_balance_getter" if profile is not None else "legacy_ir_balance_role",
                  truncated=detector.truncated,
                  unresolved=dict(sorted(Counter(r["reason"] for r in ir["unresolved"]).items())),
                  candidates=[], self_debits=[])
    for e in detector.writes:
        segments = e["storage"]["segments"]
        if (e["implementation_scope"] != "entry_execution_scope" or
                not same(e["execution_address"], detector.host) or len(segments) != 1 or
                segments[0]["kind"] != "index" or segments[0]["key_type"] not in ("address", "address payable") or
                not re.fullmatch(r"uint\d+", e["target_type"])):
            continue
        root = e["storage"]["root"]
        if profile is not None:
            ledger = profile["ledgers"].get(str(root["declaration_id"])) if profile["fungible"] else None
        else:
            ledger = e.get("ledger") if role(e) == "balance" else None
        if not ledger:
            continue
        change = deduction(e, detector)
        if not change:
            continue
        holder = segments[0]["key"]
        operation, amount = change
        if same(unwrap(holder, detector), detector.caller):
            result["self_debits"].append(dict(effect=e["id"], holder=describe(detector.caller), source=anchor(e)))
            continue
        row = dict(kind="direct_debit", effect=e["id"], caller=describe(detector.caller),
                   asset=dict(host=entry["host"], executor=describe(e["execution_address"])),
                   ledger=dict(declaration_id=root["declaration_id"], name=root["name"], slot=e["target"],
                               basis=ledger["basis"], source=anchor(ledger)),
                   holder=symbolic(holder), amount={**symbolic(amount), "units": ledger.get("units", "unverified")},
                   operation=operation, branch_values=(e["value"]["alternatives"] if operation == "conditional_decrease" else []),
                   path=e["path"], conditions=e["conditions"], source=anchor(e))
        result["candidates"].append(row)
    return result


def origin_is_caller(detector, holder, debit):
    if (holder.get("kind"), holder.get("text")) != ("member", "tx.origin") or detector.truncated:
        return None
    for cid in sorted(detector.guards(debit["conditions"])):
        guard = detector.conditions[cid]
        predicate = guard.get("predicate") or {}
        args = predicate.get("operands", [])
        if len(args) != 2 or (predicate.get("operator"), guard["holds"]) not in (("==", True), ("!=", False)):
            continue
        left, right = (unwrap(arg, detector) for arg in args)
        if ((same(left, holder) and same(right, detector.caller)) or
                (same(right, holder) and same(left, detector.caller))):
            return cid
    return None


def authorize(ir, snapshot):
    if snapshot != queue(ir):
        raise ValueError("Candidate snapshot does not match the supplied IR and selector")
    detector = Detector(ir)
    judgments = []
    for row in snapshot["candidates"]:
        e = detector.effects[row["effect"]]
        holder = keys(e)[0]
        _, delta = deduction(e, detector)
        identity = origin_is_caller(detector, holder, e)
        budget = certified_allowance(detector, row, snapshot["candidates"])
        if identity:
            status, reason, evidence = "supported", "origin_equals_immediate_caller_on_path", [identity]
        elif budget:
            status, reason, evidence = "supported", "every_path_has_holder_or_consumed_allowance", budget
        else:
            detector.debit({**e, "delta": delta}, holder, DIRECT)
            fact = detector.facts.pop()
            status, reason = fact["status"], fact["reason"]
            evidence = [r["id"] for r in fact["evidence"] if r["id"] != e["id"]]
            if status == "supported" and reason == "checked_and_consumed_matching_allowance":
                status, reason = "review", "single_spend_scope_unproven"
            if row["operation"] == "conditional_decrease":
                status, reason = "review", "conditional_quantity_or_policy_unresolved"
            if row["amount"]["units"] == "getter_conversion_input" and reason != "payer_is_initiator":
                status, reason = "review", "getter_conversion_requires_unit_and_policy_binding"
            if row["amount"]["units"] == "unverified" and status == "supported" and reason != "payer_is_initiator":
                status, reason = "review", "legacy_asset_units_unverified"
        judgments.append(dict(effect=e["id"], status=status, reason=reason,
                              evidence=[dict(id=ref, **anchor(detector.rows[ref])) for ref in [e["id"], *evidence]]))
    return dict(schema="direct-debit-review/v1", ir_sha256=snapshot["ir_sha256"],
                queue_sha256=digest(snapshot), judgments=judgments)


def certified_allowance(d, row, candidates):
    """A single debit, no opaque calls, one allowance update, every incoming path covered."""
    if (len(candidates) != 1 or row["operation"] != "subtract" or row["amount"]["units"] != "token" or
            d.ir["unresolved"] or d.truncated or any(f["kind"] not in
            ("entry", "internal", "library_internal", "modifier") for f in d.frames.values())):
        return []
    debit = d.effects[row["effect"]]
    holder = keys(debit)[0]
    _, qty = deduction(debit, d)
    pays = [w for w in d.writes if role(w) == "allowance"]
    if len(pays) != 1:
        return []
    pay = pays[0]
    if str(pay["storage"]["root"]["declaration_id"]) not in d.ir.get("debit_profile", {}).get("allowances", {}):
        return []
    pair = keys(pay)
    spend = deduction(pay, d)
    if (pay["implementation_scope"] != "entry_execution_scope" or len(pair) != 2 or
            not same(unwrap(pair[0], d), holder) or not same(unwrap(pair[1], d), d.caller) or
            not spend or spend[0] != "subtract" or not same(spend[1], qty) or
            d.order[pay["id"]] >= d.order[debit["id"]] or
            any(w["id"] != pay["id"] and w["storage"]["root"]["declaration_id"] ==
                pay["storage"]["root"]["declaration_id"] for w in d.writes)):
        return []
    spend_guards = set(pay["conditions"])

    def prove(ids, depth=0):
        if depth > 16:
            return None
        guards = d.guards(ids)
        eq = d.equal_caller(holder, sorted(guards))
        if eq:
            return [eq]
        for cid in sorted(guards):
            c = d.conditions[cid]
            p = c.get("predicate") or {}
            operands = p.get("operands", [])
            if len(operands) != 2:
                continue
            a, b = operands
            if not indexed_read(unwrap(a, d), pay):
                a, b = b, a
                if not indexed_read(unwrap(a, d), pay):
                    continue
            op = p.get("operator")
            if ((op == "==" and c["holds"]) or (op == "!=" and not c["holds"])) and (
                    (b["kind"], b["text"]) in {("member", "type(uint256).max"), ("member", "type(uint).max"),
                                             ("unary", "~uint256(0)"), ("unary", "~uint(0)")}) and not b["origins"]:
                return [cid]
            enough = op == (">=" if a is operands[0] else "<=")
            if c["holds"] and enough and same(b, qty) and spend_guards.issubset(guards):
                return [cid, pay["id"]]
        for cid in ids:
            c = d.conditions[cid]
            if c["kind"] == "path_merge" and c["alternatives"]:
                # Each arm inherits only the predicates proved common to this join.
                inherited = sorted(guards)
                arms = [prove(inherited + arm, depth + 1) for arm in c["alternatives"]]
                if all(arms):
                    return list(dict.fromkeys([cid, *(item for arm in arms for item in arm)]))
        return None
    return prove(debit["conditions"]) or []


def read_ir(path):
    blob = json.load(sys.stdin) if path == "-" else json.loads(Path(path).read_text())
    return blob.get("ir", blob)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="stage", required=True)
    for stage in ("select", "review"):
        cmd = subs.add_parser(stage)
        cmd.add_argument("ir")
        if stage == "review":
            cmd.add_argument("--candidates", type=Path, required=True)
    args = cli.parse_args()
    ir = read_ir(args.ir)
    try:
        result = queue(ir) if args.stage == "select" else authorize(ir, json.loads(args.candidates.read_text()))
    except ValueError as err:
        cli.error(str(err))
    print(json.dumps(result, ensure_ascii=False, indent=2))
