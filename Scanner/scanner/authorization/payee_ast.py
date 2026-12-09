"""Recover two local payment/use shapes from a name-stripped Solidity AST."""
from itertools import combinations


def nodes(value):
    if isinstance(value, dict):
        if "nodeType" in value and "id" in value:
            yield value
        for child in value.values():
            yield from nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from nodes(child)


def project(value):
    """Retain declaration links and structural facts. No paths, spans or business names."""
    if isinstance(value, list):
        return [project(child) for child in value]
    if not isinstance(value, dict):
        return value
    fields = ("nodeType id referencedDeclaration parameters arguments expression "
              "baseExpression indexExpression initialValue declarations body statements "
              "eventCall leftHandSide rightHandSide operator stateVariable kind modifiers "
              "visibility nodes members").split()
    clean = {k: project(value[k]) for k in fields if k in value}
    kind, name = value.get("nodeType"), value.get("name")
    if kind == "Identifier" and (value.get("referencedDeclaration", 0) < 0 or value.get("referencedDeclaration", 0) >= 2**31):
        clean["builtin"] = name if name in ("require", "msg", "this") else None
    if kind == "MemberAccess":
        member = value["memberName"]
        if member in ("sender", "transferFrom", "mint"):
            clean["op"] = member
    if kind == "EventDefinition" and name == "Transfer":
        clean["op"] = name
    if kind == "Literal":
        clean["zero"] = value.get("kind") == "number" and value.get("value") == "0"
    return clean


def term(expr, env, decl):
    kind = expr.get("nodeType")
    ref = expr.get("referencedDeclaration")
    if expr.get("builtin") == "this":
        return ("self",)
    if kind == "Identifier":
        if ref in env:
            return env[ref]
        if decl.get(ref, {}).get("stateVariable"):
            return ("state", ref)
    if kind == "IndexAccess" and expr.get("indexExpression"):
        return ("index", term(expr["baseExpression"], env, decl), term(expr["indexExpression"], env, decl))
    if kind == "MemberAccess":
        base = expr["expression"]
        if base.get("builtin") == "msg" and expr.get("op") == "sender":
            return ("caller",)
        if decl.get(ref, {}).get("nodeType") == "VariableDeclaration":
            return ("field", term(base, env, decl), ref)
    if kind == "FunctionCall" and expr.get("kind") == "typeConversion" and len(expr["arguments"]) == 1:
        return term(expr["arguments"][0], env, decl)
    if expr.get("zero"):
        return ("zero",)
    return ("unknown", expr.get("id"))


def mint_parameters(fn, decl):
    """Find a direct ledger increment and a matching zero-source Transfer event."""
    params = fn["parameters"]["parameters"]
    env = {p["id"]: ("param", i) for i, p in enumerate(params)}
    statements = (fn.get("body") or {}).get("statements", [])
    for a, b in zip(statements, statements[1:]):
        expr = a.get("expression", {})
        event = b.get("eventCall", {})
        if expr.get("operator") != "+=" or decl.get(event.get("expression", {}).get("referencedDeclaration"), {}).get("op") != "Transfer":
            continue
        lhs = term(expr["leftHandSide"], env, decl)
        rhs = term(expr["rightHandSide"], env, decl)
        args = [term(x, env, decl) for x in event["arguments"]]
        if (lhs[0] == "index" and lhs[1][0] == "state" and lhs[2][0] == rhs[0] == "param"
                and args == [("zero",), lhs[2], rhs]):
            return lhs[2][1], rhs[1]


def inspect_entry(fn, decl):
    statements = fn["body"]["statements"]
    # Only reason about sequences. Unsupported control flow generates no binding.
    if fn["modifiers"] or any(s["nodeType"] not in ("ExpressionStatement", "VariableDeclarationStatement") for s in statements):
        return []
    env = {p["id"]: ("param", i) for i, p in enumerate(fn["parameters"]["parameters"])}
    payments, pool_calls, issues, evidence = [], [], [], []
    for s in statements:
        if s["nodeType"] == "VariableDeclarationStatement":
            ds = s["declarations"]
            if len(ds) == 1 and ds[0] and s.get("initialValue"):
                env[ds[0]["id"]] = term(s["initialValue"], env, decl)
            continue
        call = s["expression"]
        if call.get("nodeType") == "Assignment":
            env.pop(call["leftHandSide"].get("referencedDeclaration"), None)
        if call.get("nodeType") != "FunctionCall":
            continue
        checked = call["expression"].get("builtin") == "require" and bool(call["arguments"])
        if checked:
            call = call["arguments"][0]
            if call.get("nodeType") != "FunctionCall":
                continue
        target = call["expression"]
        args = [term(x, env, decl) for x in call["arguments"]]
        receiver = term(target.get("expression", {}), env, decl)
        loc = s["id"]
        if target.get("op") == "transferFrom" and len(args) == 3 and args[0] == ("caller",):
            payments.append((loc, receiver, args[1], args[2], checked))
        elif target.get("op") == "mint" and args == [("self",)]:
            pool_calls.append((loc, receiver))
        elif target.get("op") == "mint" and len(args) == 2 and args[0] == ("caller",):
            if receiver[0] == "field" and receiver[1][0] == "state":
                issues.append((loc, tuple(payments), tuple(pool_calls)))
        elif target.get("nodeType") == "Identifier":
            helper = decl.get(target.get("referencedDeclaration"), {})
            if helper.get("visibility") not in ("internal", "private") or not helper.get("body"):
                continue
            pair = mint_parameters(helper, decl)
            if pair and args[pair[0]] == ("caller",):
                for pay, asset, dest, qty, ok in payments:
                    if (len(statements) == 2 and ok and asset[0] == dest[0] == "state"
                            and qty[0] == "param" and args[pair[1]] == qty):
                        evidence.append(dict(shape="checked_conversion", payments=[pay], credit=loc,
                                             helper=helper["id"], checked=[ok]))
    order = {s["id"]: i for i, s in enumerate(statements)}
    for credit, pays, pools in issues:
        for first, second in combinations(pays, 2):
            uses = []
            for pay, asset, dest, _, _ in (first, second):
                if (asset[0] != "param" or dest[0] != "index" or dest[2] != asset
                        or dest[1][0] != "field" or dest[1][1][0] != "state"):
                    break
                use = next((pos for pos, recv in pools if recv == dest and order[pos] > order[pay]), None)
                if use is None:
                    break
                uses.append(use)
            if len(uses) == 2 and first[1] == second[1] and first[2] != second[2]:
                evidence.append(dict(shape="paired_pool_intent", payments=[first[0], second[0]],
                                     uses=uses, credit=credit, checked=[first[4], second[4]]))
    return evidence
