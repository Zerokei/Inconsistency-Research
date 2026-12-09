"""Symbolic operands and independent evidence from typed source IR."""
from functools import lru_cache
import re

from ..static_facts import EntryOperations


TRUE, FALSE = ("bool", True), ("bool", False)


def either(*items):
    items = tuple(dict.fromkeys(x for x in items if x != FALSE))
    return TRUE if TRUE in items else FALSE if not items else items[0] if len(items) == 1 else ("or", *items)


def both(*items):
    items = tuple(dict.fromkeys(x for x in items if x != TRUE))
    return FALSE if FALSE in items else TRUE if not items else items[0] if len(items) == 1 else ("and", *items)


def eq(a, b):
    return TRUE if a == b else ("=", a, b)


def path(ids):
    return both(*( ("g", i) for i in ids ))


def strip_outer(text):
    while text.startswith("(") and text.endswith(")"):
        depth = 0
        for i, char in enumerate(text):
            depth += (char == "(") - (char == ")")
            if not depth:
                break
        if i != len(text) - 1:
            break
        text = text[1:-1].strip()
    return text


@lru_cache(maxsize=48000)
def parse_bool(src):
    text = strip_outer(src)
    if text in ("true", "false"):
        return TRUE if text == "true" else FALSE
    pairs, depth, quoted = [], 0, None
    for i, c in enumerate(text):
        if quoted:
            if c == quoted and (i == 0 or text[i-1] != "\\"):
                quoted = None
            continue
        if c in ('"', "'"):
            quoted = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif depth == 0 and c in "|&=!<>":
            pairs.append(i)
    for choices in (("||",), ("&&",), ("==", "!=", ">=", "<=", ">", "<")):
        for i in pairs:
            op = next((v for v in choices if text.startswith(v, i)), None)
            if not op or i == 0:
                continue
            left, right = text[:i].strip(), text[i+len(op):].strip()
            if not left or not right:
                continue
            if op in ("&&", "||"):
                return (both if op == "&&" else either)(parse_bool(left), parse_bool(right))
            return ("=" if op == "==" else "distinct" if op == "!=" else op, strip_outer(left), strip_outer(right))
    if text.startswith("!"):
        return ("not", parse_bool(text[1:]))
    return ("pred", text)


def atoms(formula):
    if formula[0] in ("and", "or", "not"):
        for f in formula[1:]:
            yield from atoms(f)
    elif formula[0] not in ("bool", "g"):
        yield formula


IDENT = re.compile(r"(?<![\w.$])[A-Za-z_$][A-Za-z0-9_$]*")
ARG = re.compile(r"(?<![\w$])A\d+\b")
TRANSFER = {"asset_transfer_intent", "native_transfer_intent"}
GRANT = {"allowance_grant_intent", "approval_call_intent", "operator_grant_intent", "token_approval_intent"}
MINT = {"issuance", "mint_call_intent", "share_mint_intent", "share_deposit_intent"}


class Projection:
    def __init__(self, ir, entry, state):
        self.ir, self.entry, self.state = ir, entry, state
        self.values, self.frames, self.effects = ir["values"], ir["frames"], ir["effects"]
        self.inputs = {f"parameter:{id_}": (f"A{i}", n) for id_, i, n, _ in ir["params"]}
        self.rs = {"state:" + i: ("R" + i, v["name"]) for i, v in state.items()}
        # The same source expression can observe different external states. Preserve
        # return identities when multiple evaluations share the same source spelling.
        observations = {}
        self.observation = {}
        for i, value in enumerate(self.values[1:], 1):
            reads = tuple(sorted(o.rsplit(":", 1)[1] for o in value.get("o", []) if o.startswith("return:frame:")))
            if reads:
                spelling = self.norm(value["s"], value.get("o", []))
                observations.setdefault(spelling, set()).add(reads)
                self.observation[i] = (spelling, reads)
        self.repeated_reads = {s for s, reads in observations.items() if len(reads) > 1}
        self.vcache = {}
        self.guards = [None]
        for c in ir["conds"][1:]:
            if "or" in c:
                f = either(*(path(ids) for ids in c["or"]))
            else:
                f = self.boolean(c["v"])
                if c["yes"] is False:
                    f = ("not", f)
            self.guards.append(f)
        self.positive = sorted({a for f in self.guards[1:] for a in atoms(f)})
        self.by_entry = entry["signature"].split("(", 1)[0]
        self.root_end = self.frames[1].get("end")
        self.economic_writes = set()
        self.operations = EntryOperations(ir)
        self.effects = self.operations.all_effects
        self.operations.normalize_writes(self)
        self.own = self.operations.effects
        self.writes = self.operations.writes
        self.pulls = [e for e in self.own if e["k"] in TRANSFER and "from" in e]

    def norm(self, text, origins):
        substitutions = dict()
        for o in origins:
            item = self.inputs.get(o) or self.rs.get(o)
            if item and item[1]:
                substitutions[item[1]] = item[0]
        text = text.replace("msg.sender", "U").replace("msg.value", "valueIn").replace("tx.origin", "originTx")
        text = re.sub(r"address\s*\(\s*this\s*\)", "S", text)
        text = re.sub(r"(?:address|payable)\s*\(\s*(0x0+|0)\s*\)", "0", text, flags=re.I)
        result = IDENT.sub(lambda m: substitutions.get(m[0], m[0]), text)
        result = re.sub(r"\b(?:address|payable)\((A\d+|R\d+|U|S)\)", r"\1", result)
        return strip_outer(re.sub(r"\s+", "", result))

    def val(self, index, depth=0):
        if not index:
            return "missing"
        if index in self.vcache:
            return self.vcache[index]
        v = self.values[index]
        kind = v["k"]
        result = self.norm(v["s"], v.get("o", []))
        if kind == "entry_sender":
            result = "U"
        elif kind == "entry_contract":
            result = "S"
        elif kind == "entry_parameter" and len(v.get("o", [])) == 1 and v["o"][0] in self.inputs:
            result = self.inputs[v["o"][0]][0]
        elif kind == "internal_result" and v.get("r") and depth < 12:
            ret = self.frames[v["r"]]["out"]
            if ret and ret != index:
                result = self.val(ret, depth + 1)
        elif v.get("alt") and depth < 12:
            choices = {self.val(a[1], depth + 1) for a in v["alt"] if a[1] and a[1] != index}
            if len(choices) == 1:
                result = choices.pop()
        if index in self.observation and kind != "internal_result":
            spelling, reads = self.observation[index]
            if spelling in self.repeated_reads:
                result = "observed_" + "_".join(reads) + "(" + result + ")"
        if v.get("imprecise") or result == "…":
            result = f"unknown_{index}({result})"
        self.vcache[index] = result
        return result

    def boolean(self, index):
        if not index:
            return TRUE
        v = self.values[index]
        if v.get("r") and self.frames[v["r"]]["out"] and self.frames[v["r"]]["out"] != index:
            return parse_bool(self.val(self.frames[v["r"]]["out"]))
        if v.get("op") in ("==", "!=", "<", ">", "<=", ">=") and len(v.get("x", [])) == 2:
            return ({"==": "=", "!=": "distinct"}.get(v["op"], v["op"]), *(self.val(i) for i in v["x"]))
        return parse_bool(self.val(index))

    def actor(self, value):
        return value in ("U", "originTx") or ARG.search(value) is not None

    def frame_names(self, i):
        result = []
        while i:
            f = self.frames[i]
            if f["n"]:
                result.append(f["owner"] + "." + f["n"].split("(", 1)[0])
            i = f["p"]
        return result

    def guards_for(self, e):
        return both(path(e["c"]), FALSE if self.root_end is None else path(self.root_end))

    def keys(self, effect):
        return [(t, self.val(v)) for t, v in effect["slot"]["seg"] if t != "field"]

    def principal(self, e):
        keys = self.keys(e)
        return next((v for t, v in keys if t.startswith("address") or t.startswith("contract ")), None)

    def eligible_ledger(self, e):
        meaning = self.operations.settlements.get(e["i"])
        if meaning:
            return meaning["role"]=="accrual" and e["i"] in self.economic_writes
        cell = e['slot']
        layout = tuple(v if tag == 'field' else None for tag,v in cell['seg'])
        return (cell['id'] == getattr(self, 'balance_slot', None)
                or (cell['id'],layout) in getattr(self,'redeemed_layouts', ()))
