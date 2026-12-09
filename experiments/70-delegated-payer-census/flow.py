"""Static provenance of a payment argument, within one registered Solidity unit."""
from collections import defaultdict, deque
from hashlib import sha256
import re

from accounting import family
from solidity import parse
from syntax_facts import fixed_sinks, local_calls

IDENT = r"[A-Za-z_$][\w$]*"
MEMBER = rf"{IDENT}(?:\s*\.\s*{IDENT})*"
CALLER = "@caller"
UNKNOWN = "?"
FIELDS_LIMIT = 6


def resolver(fn):
    """Bind formals and immutable simple local copies. Keep unresolved values explicit."""
    names = {p["name"]: f"#{i}" for i, p in enumerate(fn["parameters"]) if p["name"]}
    body = " ".join(fn["body_tokens"])
    aliases = {}
    for match in re.finditer(rf"\b(?:address(?: payable)?|{IDENT} (?:memory|calldata)) ({IDENT}) = ({MEMBER}|_msgSender \( \)) ;", body):
        name, value = match.groups()
        if len(re.findall(rf"\b{re.escape(name)} (?:=(?!=|>)|\+=|-=)", body)) == 1:
            aliases[name] = value

    def resolve(expr, seen=()):
        expr = expr.strip()
        if expr in {"msg . sender", "_msgSender ( )"}:
            return CALLER
        if expr == "address ( this )":
            return "@contract"
        cast = re.fullmatch(r"(?:payable|address) \( (.+) \)", expr)
        if cast:
            return resolve(cast[1], seen)
        if not re.fullmatch(MEMBER, expr):
            return UNKNOWN
        base, *fields = expr.replace(" ", "").split(".")
        if base in seen:
            return UNKNOWN
        if base in aliases:
            value = resolve(aliases[base], (*seen, base))
        else:
            value = names.get(base, UNKNOWN)
        return extend(value, fields)

    # A simple mandatory prefix require may constrain an address parameter or field.
    # Once control flow or a non-require statement is encountered, stop proving guards.
    bound = set()
    prefix = body
    while prefix.startswith("require ( "):
        close = prefix.find(" ;")
        if close < 0:
            break
        statement, prefix = prefix[:close], prefix[close + 2:].lstrip()
        if not statement.endswith(" )"):
            break
        cond = statement[len("require ( "):-2].split(" ,", 1)[0]
        parts = cond.split(" == ")
        if len(parts) == 2:
            left, right = map(resolve, parts)
            if CALLER in (left, right):
                value = right if left == CALLER else left
                # A reassignment after a guard makes this lexical proof unreliable.
                label = parts[1] if left == CALLER else parts[0]
                if value.startswith("#") and not re.search(rf"(?<!\w){re.escape(label)} (?:=(?!=|>)|\+=|-=)", body):
                    bound.add(value)
    return resolve, bound


def extend(root, fields):
    if root == UNKNOWN or root.count(".") + len(fields) > FIELDS_LIMIT:
        return UNKNOWN
    return ".".join([root, *fields])


def substitute(term, args):
    if not term.startswith("#"):
        return term
    base, *fields = term.split(".")
    index = int(base[1:])
    return extend(args[index], fields) if index < len(args) else UNKNOWN


def assess_source(source, dependency_sections, comparable_names):
    decls = parse(source)["contracts"]
    by_name = {d["name"]: d for d in decls}
    libraries = {d["name"] for d in decls if d["kind"] == "library"}
    comp = {b["name"] for n in comparable_names for b in family(n, by_name)}
    # Use the declaring lineage; unqualified calls may resolve to same-arity overloads.
    lineage = {n: [base["name"] for base in family(n, by_name)] for n in by_name}
    functions = []
    by_shape = defaultdict(list)
    for decl in decls:
        for fn in decl["functions"]:
            if not fn["has_body"]:
                continue
            idx = len(functions)
            functions.append((decl, fn))
            by_shape[decl["name"], fn["name"], len(fn["parameters"])].append(idx)
    callers = defaultdict(list)
    witnesses = [dict() for _ in functions]
    guards = []
    tasks = deque()

    def record(idx, term, site, form, path):
        if term in guards[idx]:
            term = CALLER
        key = (term, site, form)
        old = witnesses[idx].get(key)
        if old is None or (len(path), path) < (len(old), old):
            witnesses[idx][key] = path
            tasks.append((idx, key))

    for idx, (decl, fn) in enumerate(functions):
        resolve, bound = resolver(fn)
        guards.append(bound)
        for tokens, site, form in fixed_sinks(fn, source, libraries):
            record(idx, resolve(" ".join(tokens)), site, form, ())
        for qualifier, name, args, line in local_calls(fn, libraries):
            if qualifier in libraries:
                targets = [qualifier]
            elif qualifier == "super":
                targets = lineage[decl["name"]][1:]
            elif qualifier is None:
                targets = lineage[decl["name"]]
            else:
                continue
            for target in targets:
                for callee in by_shape.get((target, name, len(args)), ()):
                    target_fn = functions[callee][1]
                    if target != decl["name"] and target_fn["visibility"] == "private":
                        continue
                    if target_fn["kind"] != "function":
                        continue
                    values = tuple(resolve(" ".join(arg)) for arg in args)
                    callers[callee].append((idx, values, line))
    while tasks:
        fn_idx, key = tasks.popleft()
        term, site, form = key
        path = witnesses[fn_idx][key]
        for caller, args, line in callers[fn_idx]:
            record(caller, substitute(term, args), site, form, (line, *path))

    entries = []
    for idx, (decl, fn) in enumerate(functions):
        if (decl["kind"] != "contract" or fn["kind"] in {"constructor", "modifier"} or fn["readonly"]
                or fn["visibility"] not in {"public", "external"} or fn["name"] == decl["name"]
                or re.search("mock|harness|^test|test$", decl["name"], re.I)
                or any(s["start_line"] <= decl["start_line"] <= s["end_line"] for s in dependency_sections)):
            continue
        raw = source[fn["start_offset"]:fn["end_offset"]]
        effects = [dict(payer=t, site=s, form=f, via=list(path))
                   for (t, s, f), path in sorted(witnesses[idx].items())]
        entries.append(dict(declaration=decl["name"], signature=fn["signature"], start=fn["start_line"],
                            digest=sha256(raw.encode()).hexdigest(), comparable=decl["name"] in comp,
                            effects=effects))
    return entries
