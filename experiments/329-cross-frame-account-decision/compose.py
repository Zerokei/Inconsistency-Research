"""Build an outer decision for a source-proven movement into the immediate caller.

An instance binding is conditional on the declared target being used at this
call. Neither the callee's permission to accept the caller nor the caller's
subsequent bookkeeping grants authority to the originating requester.
"""
from collections import Counter
import re

from scanner.authorization.accounts import address_key
from scanner.authorization.terms import both


def callee_term(term, arguments, instance):
    if term == "U":
        return "S"
    if term == "S":
        return instance
    if term.isdecimal() or term == "originTx":
        return term
    if re.fullmatch(r"R\d+", term):
        return f"{instance}.{term}"
    arg = re.fullmatch(r"A(\d+)", term)
    if arg and int(arg[1]) < len(arguments):
        return arguments[int(arg[1])]
    return None


def bind_formula(formula, child, arguments, instance):
    op, *args = formula
    if op == "g":
        return bind_formula(child.guards[args[0]], child, arguments, instance)
    if op == "bool":
        return formula
    if op in ("not", "and", "or"):
        items = [bind_formula(a, child, arguments, instance) for a in args]
        return None if None in items else (op, *items)
    terms = [callee_term(a, arguments, instance) for a in args]
    return None if None in terms else (op, *terms)


def custody(child):
    """Summarize local paired movements, keeping the unmodified child guards."""
    if child.ir["unknown"] or child.ir["limits"]["truncated"] or child.root_end is None:
        return
    writes = [w for w in child.own if w["k"] == "state_write"]
    # Other storage effects, callbacks or opaque code need their own effect summary.
    if (len(writes) != 2 or any(e["k"] not in ("event","state_write","balance_movement")
                                for e in child.effects)):
        return
    for debit in writes:
        if debit["op"] != "subtract" or not child.eligible_ledger(debit):
            continue
        credit = next(w for w in writes if w is not debit)
        delta = child._value_id(debit.get("delta"))
        if (credit["op"] != "add" or debit["slot"]["id"] != credit["slot"]["id"]
                or debit["f"] != credit["f"] or credit["i"] <= debit["i"] or debit["c"] != credit["c"]
                or delta is None or delta != child._value_id(credit.get("delta"))):
            continue
        left, right = debit["slot"]["seg"], credit["slot"]["seg"]
        if len(left) != len(right) or [k for k,_ in left] != [k for k,_ in right]:
            continue
        differences = [(t,a,b) for (t,a),(_,b) in zip(left,right) if a != b]
        if len(differences) != 1:
            continue
        typ, source, dest = differences[0]
        if not address_key(typ) or child.val(dest) != "U" or not re.fullmatch(r"A\d+", child.val(source)):
            continue
        if child.principal(debit) != child.val(source):
            continue
        fixed = [(t, child.val(a)) for (t,a),(_,b) in zip(left,right) if t != "field" and a == b]
        yield debit, credit, source, fixed


def decisions(parent, child, link):
    call = next(e for e in parent.own if e["i"] == link["effect"])
    frame = parent.frames[call["f"]]
    arguments = [parent.val(i) for i in frame["args"]]
    if parent.root_end is None or child.root_end is None:
        return
    instance = "calleeInstance"
    receiver = parent.val(call["target"])
    for debit, credit, account, fixed in custody(child):
        holder = callee_term(child.val(account), arguments, instance)
        amount = callee_term(child.val(debit["delta"]), arguments, instance)
        keys = [callee_term(x, arguments, instance) for _,x in fixed]
        if (not holder or not (holder == "U" or re.fullmatch(r"A\d+", holder))
                or not amount or None in keys):
            continue
        inner = bind_formula(child.guards_for(debit), child, arguments, instance)
        if inner is None:
            continue
        # Distinguish the named execution instances. A movement between the same
        # account, or a zero delta, supplies no debit for this decision.
        scope = [instance, f"{instance}.R{debit['slot']['id']}", *keys]
        g = parent.decision(call, scope, holder)
        g.path.append(g.predicate(both(inner, ("=", receiver, instance), ("distinct", instance, "S"),
                                       ("distinct", "U", "S"), ("distinct", "U", instance),
                                       ("distinct", holder, "S"), ("distinct", holder, instance),
                                       (">", amount, "0"))))
        g.basis("object", "U", "requester's own account")
        # Keep site evidence separate. A subsequent write in another branch must
        # pass a joint path check before it can corroborate the economic effect.
        required = Counter([("address",holder), *[("address" if address_key(t) else t,k)
                                                   for (t,_),k in zip(fixed,keys)]])
        following = []
        for w in parent.writes:
            if w["k"] != "state_write" or w["i"] <= call["i"] or w["op"] != "add":
                continue
            coords = Counter(("address" if address_key(t) else t, parent.val(i))
                             for t,i in w["slot"]["seg"] if t != "field")
            if required <= coords:
                following.append(w)
        yield g, call, debit, credit, following


def same_value_paths(model, value, desired, seen=frozenset()):
    """Return alternatives that carry this exact amount; taint and spelling are insufficient."""
    if not value or value in seen:
        return
    v = model.values[value]
    if v.get("imprecise"):
        return
    if value == desired and v["k"] in ("entry_parameter", "literal"):
        yield ()
    elif v["k"] == "internal_result" and v.get("r"):
        yield from same_value_paths(model, model.frames[v["r"]]["out"], desired, seen | {value})
    elif v["k"] == "path_choice":
        for guards, branch in v.get("alt", ()):
            for tail in same_value_paths(model, branch, desired, seen | {value}):
                yield (*guards, *tail)
