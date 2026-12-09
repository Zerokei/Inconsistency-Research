"""Symbolic operands and independent evidence from typed source IR."""
from functools import lru_cache
import re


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
REF = re.compile(r"(?<![\w$])R(\d+)\b")
AUTH = re.compile(r"owner|^userAddress$|admin|operator|manager|migrat|bridge|relay|handler|router|govern|controller|"
                  r"minter|issuer|pool|vault|factory|roles?|whitelist|allowlist|approv|trust|guardian|distribut|"
                  r"executor|keeper|auth|strateg|coordinator|permission|registr|gateway|consum|tokencontract|erc721|erc1155", re.I)
LEDGER = re.compile(r"balance|units|owned|credit|claimable|reward|entitl|shares|stake|deposit|principal|drawable|collateral|position", re.I)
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
        self.own = [e for e in self.effects if not e.get("conditional") and not e.get("caught")]
        self.writes = [e for e in self.own if "slot" in e]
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

    def refs(self, v):
        return [self.state[i]["name"] for i in REF.findall(v) if i in self.state]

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

    def authority(self, subject, *, peer=False):
        accepted = []
        for atom in self.positive:
            if atom[0] in ("=", "distinct"):
                l, r = atom[1:]
                other = r if l == subject else l if r == subject else None
                if other and other not in ("U", "S", "0") and not ARG.search(other) and (
                        any(AUTH.search(name) for name in self.refs(other)) or
                        re.search(r"(?:owner|admin|governance|manager|minter|factory)\(\)$", other, re.I)):
                    accepted.append(eq(subject, other))
            elif atom[0] == "pred":
                s = atom[1]
                if not re.search(r"(?:\[|\(|,)" + re.escape(subject) + r"(?:\]|\)|,)", s):
                    continue
                receiver = s.split("(",1)[0].rsplit(".",1)[0]
                if ARG.search(receiver) and "." in s.split("(",1)[0]:
                    continue
                if not peer and ARG.search(s):
                    continue
                names = self.refs(s)
                # The relation must be positive; blocklists and exemption conditions do not grant an operation.
                if re.search(r"black|blocklist|feeexempt|paused|restricted", s + "".join(names), re.I):
                    continue
                if re.search(r"hasRole\(|is[A-Za-z]*Approved\(|isApprovedForAll\(|isAuthorized\(|isWhitelisted\(", s, re.I) or any(
                        re.search(r"whitelist|allowlist|approved|authorized|operators|managers|trusted|permissions|roles", n, re.I)
                        for n in names):
                    if not peer or subject != "U" or not ARG.search(s):
                        accepted.append(atom)
        return either(*accepted)

    def keys(self, effect):
        return [(t, self.val(v)) for t, v in effect["slot"]["seg"] if t != "field"]

    def principal(self, e):
        keys = self.keys(e)
        return next((v for t, v in keys if t.startswith("address") or t.startswith("contract ")), None)

    def eligible_ledger(self, e):
        s = e["slot"]
        declared = self.state.get(str(s["id"]), {})
        return e["ledger"] == "balance" or declared.get("ledger") in ("balance", "balance_getter") or (
            not re.search("allowance|blacklist|whitelist|approv|timestamp|time|index", s["name"], re.I)
            and LEDGER.search(s["name"]) and self.principal(e) is not None)

    def allowance(self, holder, quantity):
        permits = []
        for w in self.writes:
            if w["ledger"] != "allowance" or w["op"] != "subtract":
                continue
            keys = self.keys(w)
            if len(keys) != 2 or "delta" not in w:
                continue
            # Follow the actual indexed owner/operator, the amount and the guard of the allowance update.
            # A checked subtraction or an explicit balance check supplies the positive authority.
            ref = "R" + str(w["slot"]["id"])
            checked = any(a[0] in (">=", "<=", ">", "<") and any(ref in x for x in a[1:])
                          for a in self.positive)
            raw = (self.values[w.get("value") or 0] or {}).get("s", "")
            if not checked and ".sub(" not in raw:
                continue
            permits.append(both(path(w["c"]), eq(holder, keys[0][1]), eq("U", keys[1][1]),
                                eq(quantity, self.val(w["delta"]))))
        return either(*permits)

    def fee_recipients(self, e):
        quantity = e.get("delta") or e.get("amount_or_token_id") or e.get("shares") or e.get("amount")
        if quantity is None:
            return
        value = self.val(quantity)
        cast = re.fullmatch(r"uint(?:[0-9]+)?\(([^()]+)\)",value)
        if cast:
            value = cast[1]
        for charge in self.writes:
            if (charge["i"]>=e["i"] or charge["op"]!="subtract" or "fee" not in charge["slot"]["name"].lower()
                or self.val(charge.get("delta"))!=value):
                continue
            recipients = [key for key,v in self.state.items() if v["owner"]==charge["slot"]["owner"] and
                          re.search(r"fee.*(recipient|receiver|beneficiary)",v["name"],re.I) and v["type"].startswith("address")]
            if len(recipients)==1:
                yield "R"+recipients[0], path(charge["c"])
