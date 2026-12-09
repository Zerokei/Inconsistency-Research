"""Measure local fungible balance accounting in the frozen source corpus."""
from collections import defaultdict
from dataclasses import dataclass
import re

ID = r"[A-Za-z_$][\w$]*"
ATOM = rf"(?:msg \. sender|tx \. origin|_msgSender \( \)|address \( this \)|{ID}|[0-9]+)"
NUMBER_MAP = re.compile(rf"mapping \( address(?: {ID})? => uint(?:\d+)?(?: {ID})? \) (?:(?:private|internal|public|immutable|override) )*({ID})")
SENDER = "@caller"
UNKNOWN = "?"
PARAM = "#"


def family(name, contracts):
    """Declaration and same-unit bases. Interfaces may supply ABI facts."""
    found = {}
    def visit(n):
        if n in found or n not in contracts:
            return
        found[n] = contracts[n]
        for base in reversed(contracts[n]["bases"]):
            label = base.split("(")[0].strip().split(".")[-1].strip()
            visit(label)
    visit(name)
    return list(found.values())


def calls(tokens):
    ends = {}
    stack = []
    for i, t in enumerate(tokens):
        if t == "(":
            stack.append(i)
        elif t == ")" and stack:
            ends[stack.pop()] = i
    for i, token in enumerate(tokens[:-1]):
        if not re.fullmatch(ID, token) or i + 1 not in ends:
            continue
        if i and tokens[i-1] == "." and not (i > 1 and tokens[i-2] == "super"):
            continue
        parts = []
        start = i + 2
        end = ends[i+1]
        k = start
        while k < end:
            if k in ends:
                k = ends[k]
            elif tokens[k] == ",":
                parts.append(" ".join(tokens[start:k]))
                start = k + 1
            k += 1
        if start < end:
            parts.append(" ".join(tokens[start:end]))
        yield token, parts


@dataclass(frozen=True)
class Flow:
    owner: str
    amount: str
    site: int
    caller: str = ""  # Nonempty for a quantitative allowance observation.


def remap(value, args):
    if value.startswith(PARAM):
        i = int(value[1:])
        return args[i] if i < len(args) else UNKNOWN
    return value


def expressions(fn, simple_sender):
    env = {p["name"]: PARAM + str(i) for i, p in enumerate(fn["parameters"]) if p["name"]}
    env.update({"msg . sender": SENDER, "tx . origin": "@origin", "address ( this )": "@contract"})
    if simple_sender:
        env["_msgSender ( )"] = SENDER

    def resolve(expr):
        expr = expr.strip()
        if expr in env:
            return env[expr]
        return "@value:" + expr if re.fullmatch(ID + r"|\d+", expr) else UNKNOWN

    text = " ".join(fn["body_tokens"])
    # Inline a local copy only when its binding is unique and never reassigned.
    for m in re.finditer(rf"\b(?:address(?: payable)?|uint(?:\d+)?) ({ID}) = ({ATOM}) ;", text):
        if len(re.findall(rf"\b{re.escape(m[1])} (?:=|\+=|-=|\+\+|--)", text)) == 1:
            env[m[1]] = resolve(m[2])
    return resolve


def account_names(decls, functions):
    state = " ".join(" ".join(c["state_tokens"]) for c in decls)
    numbers = set(NUMBER_MAP.findall(state))
    body = " ".join(" ".join(f["body_tokens"]) for _, f in functions if f["name"] == "balanceOf"
                    and len(f["parameters"]) == 1)
    ledgers = {n for n in numbers if n == "balanceOf" or re.search(rf"\b{re.escape(n)} \[", body)}
    names = {f["name"] for c in decls for f in c["functions"]}
    token_shape = ("transfer" in names and "transferFrom" in names and
                   ("totalSupply" in names or re.search(r"\btotalSupply\b", state)))
    if not token_shape or "ownerOf" in names:
        return set(), set()
    allowance = {"allowance"}
    for _, f in functions:
        if f["name"] == "allowance" and len(f["parameters"]) == 2:
            allowance.update(re.findall(rf"\b({ID}) \[ [^\]]+ \] \[", " ".join(f["body_tokens"])))
    return ledgers, allowance


def local_flows(fn, ledgers, allowance, resolve, normalize):
    tokens = fn["body_tokens"]
    body = " ".join(tokens)
    lines = fn["body_token_lines"]
    debits, grants = set(), set()
    aliases = {}
    for m in re.finditer(rf"\b(?:uint(?:\d+)?) ({ID}) = ({ID}) \[ ({ATOM}) \] ;", body):
        if m[2] in ledgers and len(re.findall(rf"\b{re.escape(m[1])} =", body)) == 1:
            aliases[m[1]] = (m[2], m[3])
    for i, token in enumerate(tokens[:-4]):
        if token not in ledgers or tokens[i+1] != "[":
            continue
        end = next((k for k in range(i+2, min(i+12,len(tokens))) if tokens[k] == "]"), None)
        if end is None or end+1 >= len(tokens):
            continue
        owner = " ".join(tokens[i+2:end])
        op = tokens[end+1]
        if op not in {"=", "-=", "--"} and not (i and tokens[i-1] == "delete"):
            continue
        rhs_end = next((k for k in range(end+2, len(tokens)) if tokens[k] == ";"), len(tokens))
        rhs = " ".join(tokens[end+2:rhs_end])
        amount = UNKNOWN
        if i and tokens[i-1] == "delete" or op == "=" and rhs == "0":
            amount = "@whole"
        elif op == "--":
            amount = "@value:1"
        elif op == "-=":
            amount = resolve(rhs)
        elif op == "=":
            reads = [f"{token} [ {owner} ]"] + [a for a,r in aliases.items() if r == (token,owner)]
            tail = next((rhs[len(r):] for r in reads if rhs.startswith(r+" ")), "")
            m = re.match(r" (?:- (.+)$|\. sub \( (.+?)(?: ,| \)$))", tail)
            if not m:
                # Tuple-returning checked arithmetic writes through a temporary.
                local = re.fullmatch(ID, rhs)
                if not local:
                    continue
                pattern = rf"\b{re.escape(rhs)} \) = subUInt \( {re.escape(reads[0])} , ({ATOM}) \)"
                m2 = re.search(pattern, body)
                if not m2:
                    continue
                amount = resolve(m2[1])
            else:
                amount = resolve(m[1] or m[2])
        debits.add(Flow(resolve(owner), amount, lines[i]))

    access = rf"(?:\b({'|'.join(map(re.escape, sorted(allowance)))}) \[ ({ATOM}) \] \[ ({ATOM}) \]|\ballowance \( ({ATOM}) , ({ATOM}) \))"
    reads = list(re.finditer(access, body))
    for m in reads:
        owner, spender = (m[2],m[3]) if m[1] else (m[4],m[5])
        occurrences = [(m.start(),m.end())]
        alias = re.search(rf"\buint(?:\d+)? ({ID}) = $", body[:m.start()])
        if alias and len(re.findall(rf"\b{re.escape(alias[1])} =", body)) == 1:
            occurrences.extend(a.span() for a in re.finditer(rf"\b{re.escape(alias[1])}\b", body))
        forward = r"(?:>= |< |- |\. sub \( )"
        if normalize:
            forward = r"(?:>= |< |- |-= |\. sub \( )"
        for start, end in occurrences:
            after = re.match(rf" {forward}({ATOM})(?= |$)", body[end:])
            before = re.search(rf"({ATOM}) (?:<=|>) $", body[:start]) if normalize else None
            for quantity in (after, before):
                if quantity:
                    grants.add(Flow(resolve(owner), resolve(quantity[1]), fn["start_line"], resolve(spender)))
    return debits, grants


def accounting(decls, normalize):
    functions = [(c,f) for c in decls for f in c["functions"] if f["has_body"]]
    ledgers, allowances = account_names(decls, functions)
    if not ledgers:
        return []
    by_shape = defaultdict(list)
    for i, (c, f) in enumerate(functions):
        by_shape[(f["name"],len(f["parameters"]))].append(i)
    sender_defs = [f for _,f in functions if f["name"] == "_msgSender"]
    simple_sender = bool(sender_defs) and all(" ".join(f["body_tokens"]) in
        {"return msg . sender ;", "return payable ( msg . sender ) ;"} for f in sender_defs)
    facts = []
    for c, f in functions:
        resolve = expressions(f, simple_sender)
        debit, grant = local_flows(f, ledgers, allowances, resolve, normalize)
        edges = []
        for name,args in calls(f["body_tokens"]):
            for target in by_shape.get((name,len(args)), ()):
                edges.append((target,tuple(resolve(a) for a in args)))
        for mod in f["modifiers"]:
            for target in by_shape.get((mod,0), ()):
                if functions[target][1]["kind"] == "modifier":
                    edges.append((target, ()))
        facts.append((debit,grant,edges))

    # Monotone closure over a finite vocabulary of formal, caller and storage keys.
    change = True
    while change:
        change = False
        for debit, grant, edges in facts:
            for target, args in edges:
                for old, new in zip(facts[target][:2], (debit,grant),strict=True):
                    extra = {Flow(remap(x.owner,args),remap(x.amount,args),x.site,remap(x.caller,args)) for x in old}
                    if extra - new:
                        new.update(extra)
                        change = True
    result = []
    for (c,f), (debits,grants,_) in zip(functions,facts,strict=True):
        if c["kind"] != "contract" or f["kind"] == "modifier" or f["kind"] == "constructor" or f["name"] == c["name"]:
            continue
        if f["visibility"] not in {"public","external"} or f["readonly"] or not debits:
            continue
        groups = {}
        for d in debits:
            if d.owner == SENDER:
                continue
            matched = [g for g in grants if g.owner == d.owner != UNKNOWN and g.caller == SENDER]
            if d.amount != UNKNOWN and any(g.amount == d.amount for g in matched):
                groups[d] = "owner_amount"
            elif matched:
                groups[d] = "owner_only"
            else:
                groups[d] = "no_match"
        result.append((c,f,groups,debits))
    return result
