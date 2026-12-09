"""Resolve boolean helper returns at their actual call frame and source branch."""
from .terms import FALSE, TRUE, both, either, parse_bool


def _literal(value):
    if value["k"] == "literal" and value["s"] in ("true", "false"):
        return value["s"] == "true"
    if value["k"] == "default_value" and value["s"] == "default(bool)":
        return False
    return None


def _branch(model, value, before):
    """A complementary fork has exactly one live arm at the use of its result."""
    arms = value.get("alt", ())
    if len(arms) != 2:
        return None
    (left, a), (right, b) = arms
    if not left or not right or left[:-1] != right[:-1] or max(left[-1], right[-1]) >= before:
        return None
    first, second = (model.ir["conds"][k] for k in (left[-1], right[-1]))
    if (first["yes"] == second["yes"] or not first["v"] or
            any(first[k] != second[k] for k in ("f", "v", "at", "k")) or
            first["k"] not in ("branch", "short_circuit")):
        return None
    x, y = _literal(model.values[a]), _literal(model.values[b])
    if x is None or y is None:
        return None
    if x == y:
        return TRUE if x else FALSE
    return ("g", left[-1] if x else right[-1])


def frame_predicate(model, index, before):
    """Return a replacement only when a typed operand denotes a merged return."""
    if not index:
        return None
    value = model.values[index]
    frame_id = value.get("r")
    if value["k"] == "internal_result" and frame_id:
        frame = model.frames[frame_id]
        result = model.values[frame["out"]]
        if result and result["k"] == "path_choice":
            proof = None if result.get("imprecise") else _branch(model, result, before)
            # A missing or overlapping branch summary is local to this invocation.
            return proof or ("pred", f"return@{frame_id}")
    op = value.get("op")
    if op == "!" and len(value.get("x", ())) == 1:
        item = frame_predicate(model, value["x"][0], before)
        if item is not None:
            return ("not", item)
    if op in ("&&", "||") and len(value.get("x", ())) == 2:
        left, right = value["x"]
        lhs, rhs = (frame_predicate(model, i, before) for i in (left, right))
        if lhs is not None or rhs is not None:
            combine = both if op == "&&" else either
            return combine(lhs or model.boolean(left), rhs or model.boolean(right))
    return None


def resolve(model):
    outputs = {}
    for frame_id, frame in enumerate(model.frames[1:], 1):
        if frame["k"] != "internal" or not frame.get("out"):
            continue
        call = frame["n"].split("(", 1)[0] + "(" + ",".join(model.val(i) for i in frame["args"]) + ")"
        out = model.values[frame["out"]]
        # Source spelling cannot choose between repeated calls with different outcomes.
        term = ("pred", f"return@{frame_id}") if out["k"] == "path_choice" else parse_bool(model.val(frame["out"]))
        outputs.setdefault(call, set()).add(term)

    def expand(f, visited):
        op, *xs = f
        if op in ("not", "and", "or"):
            return (op, *(expand(x, visited) for x in xs))
        if op == "pred" and xs[0] not in visited:
            choices = outputs.get(xs[0], set())
            if len(choices) == 1:
                return expand(next(iter(choices)), visited | {xs[0]})
        return f

    resolved = [None]
    for i, cond in enumerate(model.ir["conds"][1:], 1):
        formula = frame_predicate(model, cond["v"], i) if "or" not in cond else None
        if formula is None:
            formula = model.guards[i]
        elif cond["yes"] is False:
            formula = ("not", formula)
        resolved.append(expand(formula, set()))
    return resolved
