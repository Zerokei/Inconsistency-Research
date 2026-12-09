"""Resolve typed call sites against the external ABI in a registered source bundle."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
import re

v3 = import_module("experiments.71-forwarding-census.v3.flows")
v1 = v3.v1
ID = r"[A-Za-z_$][\w$]*"
LOCATION = re.compile(r"\b(?:payable|memory|storage|calldata|indexed)\b")
ELEMENTARY = re.compile(r"(?:address|bool|string|bytes(?:[1-9]|[12]\d|3[0-2])?|u?int(?:\d+)|u?fixed\d+x\d+|function)")
ALIASES = {"uint": "uint256", "int": "int256", "byte": "bytes1", "fixed": "fixed128x18", "ufixed": "ufixed128x18"}


def clean(type_name):
    return re.sub(r"\s+", "", LOCATION.sub("", type_name))


def can_convert(actual, expected):
    if actual is None or actual == expected:
        return True
    lhs = re.fullmatch(r"(u?int|bytes)(\d+)", actual)
    rhs = re.fullmatch(r"(u?int|bytes)(\d+)", expected)
    if not (lhs and rhs):
        return False
    a, b = int(lhs[2]), int(rhs[2])
    return (lhs[1] == rhs[1] and a <= b) or (lhs[1] == "uint" and rhs[1] == "int" and a < b)


def ordered_args(args, parameters):
    """Solidity named arguments follow the formal order of the called interface."""
    if len(args) != 1 or not args[0] or args[0][0].value != "{":
        return args if len(args) == len(parameters) else None
    tokens = args[0]
    if tokens[-1].value != "}":
        return None
    parts, start, depth = {}, 1, 0
    for i in range(1, len(tokens)):
        token = tokens[i].value
        if depth == 0 and (token == "," or i == len(tokens) - 1):
            part = tokens[start:i]
            if len(part) < 3 or part[1].value != ":" or part[0].value in parts:
                return None
            parts[part[0].value] = part[2:]
            start = i + 1
        elif token in {"(", "{", "["}:
            depth += 1
        elif token in {")", "}", "]"}:
            depth -= 1
    names = [p["name"] for p in parameters]
    return [parts[n] for n in names] if len(names) == len(parts) and set(names) == parts.keys() else None


def fresh_contract(receiver, aliases):
    """Recognize only the freshly constructed receiver itself, never a nested argument."""
    expr = receiver
    while len(expr) >= 4 and expr[1].value == "(" and expr[-1].value == ")":
        cast = expr[0].value
        if cast not in aliases and cast not in {"address", "payable"}:
            return None
        parsed = v1._split_args(expr, 1)
        if parsed is None or len(parsed[0]) != 1 or parsed[1] != len(expr) - 1:
            return None
        expr = parsed[0][0]
    if len(expr) >= 4 and expr[0].value == "new" and expr[2].value == "(":
        parsed = v1._split_args(expr, 2)
        if parsed and parsed[1] == len(expr)-1:
            return expr[1].value
    return None


class Source:
    def __init__(self, sha, text):
        self.sha = sha
        self.text = text
        self.unit = v3.SourceUnit(text)
        self.declarations = {d["name"]: d for d in v1.parse(text)["contracts"]}
        self.aliases = {}
        self.types = defaultdict(set)
        self.abstract = set()
        tokens = v1._tokenize(text)
        closes = v3.v2._delimiter_pairs(tokens)
        owners = []
        for i, token in enumerate(tokens[:-2]):
            while owners and i > owners[-1][1]:
                owners.pop()
            name = tokens[i + 1].value
            if token.value in {"contract", "library", "interface"} and name in self.declarations:
                opening = next((j for j in range(i + 2, len(tokens)) if tokens[j].value in {";", "{"}), None)
                if opening in closes:
                    owners.append((name, closes[opening]))
                if i and tokens[i - 1].value == "abstract":
                    self.abstract.add(name)
            if token.value == "as" and i and v1._IDENTIFIER.fullmatch(name):
                self.aliases[name] = tokens[i - 1].value
            if token.value not in {"struct", "enum", "type"} or not v1._IDENTIFIER.fullmatch(name):
                continue
            definition = ()
            if token.value == "type" and tokens[i + 2].value == "is":
                end = next((j for j in range(i+3, len(tokens)) if tokens[j].value == ";"), i+3)
                definition = ("alias", "".join(t.value for t in tokens[i+3:end]))
            elif tokens[i + 2].value == "{" and i + 2 in closes:
                contents = tokens[i+3:closes[i+2]]
                if token.value == "enum":
                    count = 1 + sum(t.value == "," for t in contents)
                    definition = ("alias", f"uint{max(1, ((count - 1).bit_length() + 7) // 8) * 8}")
                else:
                    fields = v1._split_top_level_semicolons(contents)
                    definition = ("struct", *(" ".join(t.value for t in field[:-1]) for field in fields if field))
            if definition:
                self.types[name].add(definition)
                if owners:
                    self.types[owners[-1][0] + "." + name].add(definition)


@dataclass(frozen=True)
class Implementation:
    sha: str
    index: int
    contract: str
    contract_source: str


@dataclass
class Dispatch:
    target: Implementation
    args: list
    evidence: dict


class InterfaceIndex:
    def __init__(self, sources):
        self.sources = {s.sha: s for s in sources}
        self.named = defaultdict(list)
        self.definitions = defaultdict(set)
        for src in sources:
            for name in src.declarations:
                self.named[name].append(src)
            for key, definitions in src.types.items():
                self.definitions[key].update(definitions)
        # Keep caches on the bundle instance. A project can have several immutable versions.
        self.abi_type = lru_cache(maxsize=None)(self._abi_type)
        self.lineage = lru_cache(maxsize=None)(self._lineage)
        self.methods = lru_cache(maxsize=None)(self._methods)
        self.state_types = lru_cache(maxsize=None)(self._state_types)
        self.implementations = defaultdict(set)
        for src in sources:
            for decl in src.declarations.values():
                name = decl["name"]
                if decl["kind"] != "contract" or name in src.abstract:
                    continue
                # A Solidity 0.4 abstract contract may omit the abstract keyword.
                members = self.methods(src.sha, name)
                if any(not fn["has_body"] for _, _, fn, _, _ in members):
                    continue
                for origin, owner, fn, signature, returns in members:
                    if not signature or fn["readonly"]:
                        continue
                    local = self.sources[origin].unit
                    for index in local.function_ids.get((owner, fn["name"], len(fn["parameters"])), []):
                        if local.functions[index]["fn"]["start_offset"] == fn["start_offset"]:
                            self.implementations[signature, returns].add(Implementation(origin, index, name, src.sha))

    def _abi_type(self, sha, owner, raw, trail=()):
        typ = clean(raw)
        if typ.startswith("function("):
            return "function" if "external" in raw else None
        match = re.fullmatch(r"([\w.$]+)((?:\[\d*\])*)", typ)
        if not match:
            return None
        name, suffix = match.groups()
        src = self.sources[sha]
        name = src.aliases.get(name, name)
        base = ALIASES.get(name, name)
        if ELEMENTARY.fullmatch(base):
            return base + suffix
        if name in self.named:
            return "address" + suffix
        if name in trail:
            return None
        local_name = owner + "." + name
        definitions = src.types.get(local_name) or src.types.get(name) or self.definitions.get(name, set())
        if len(definitions) != 1:
            return None
        kind, *fields = next(iter(definitions))
        resolved = [self.abi_type(sha, owner, field, (*trail, name)) for field in fields]
        if not resolved or None in resolved:
            return None
        return (resolved[0] if kind == "alias" else "(" + ",".join(resolved) + ")") + suffix

    def _lineage(self, sha, name):
        # Solidity linearizes bases right-to-left using C3. Stop at an
        # ambiguous or unavailable base rather than selecting an arbitrary file.
        def linearize(unit_sha, owner, trail):
            here = (unit_sha, owner)
            if here in trail:
                return []
            src = self.sources[unit_sha]
            parents = []
            for parent in reversed(src.declarations[owner]["bases"]):
                parent = parent.split("(")[0].strip().split(".")[-1].strip()
                parent = src.aliases.get(parent, parent)
                candidates = [src] if parent in src.declarations else self.named.get(parent, [])
                if len(candidates) == 1:
                    parents.append((candidates[0].sha, parent))
            sequences = [linearize(*p, trail | {here}) for p in parents] + [parents[:]]
            output = [here]
            while any(sequences):
                head = next((s[0] for s in sequences if s and not any(s[0] in t[1:] for t in sequences)), None)
                if head is None:
                    return [here]
                output.append(head)
                for seq in sequences:
                    if seq and seq[0] == head:
                        seq.pop(0)
            return output
        return tuple(linearize(sha, name, set()))

    def _state_types(self, sha, name):
        result = {}
        for unit_sha, owner in reversed(self.lineage(sha, name)):
            result.update(v1._state_types(self.sources[unit_sha].declarations[owner]))
        return result

    def _methods(self, sha, name):
        """Read visible methods, applying the nearest definition of each full signature."""
        rows = {}
        for unit_sha, owner in self.lineage(sha, name):
            decl = self.sources[unit_sha].declarations[owner]
            for fn in decl["functions"]:
                if fn["kind"] != "function" or fn["visibility"] not in {"public", "external"}:
                    continue
                args = tuple(self.abi_type(unit_sha, owner, p["type"]) for p in fn["parameters"])
                returns = tuple(self.abi_type(unit_sha, owner, p["type"]) for p in fn["returns"])
                signature = (fn["name"], args) if None not in args and None not in returns else None
                key = signature or ("unresolved", fn["signature"])
                rows.setdefault(key, (unit_sha, owner, fn, signature, returns))
        return tuple(rows.values())

    def _arg_type(self, src, owner, arg, types):
        if not arg:
            return None
        if len(arg) >= 3 and arg[1].value == "(" and arg[-1].value == ")":
            return self.abi_type(src.sha, owner, arg[0].value)
        # v1's helper returns a partial type for complex expressions. Only trust
        # an entire variable, indexed variable or field expression for overload resolution.
        spelling = "".join(t.value for t in arg)
        if not re.fullmatch(ID + r"(?:(?:\." + ID + r")|(?:\[[\w.]+\]))*", spelling):
            return None
        if spelling in {"true", "false"}:
            return "bool"
        raw = v1._type_for_expr(arg, types, src.unit.structs)
        return self.abi_type(src.sha, owner, raw) if raw else None

    def _receiver_type(self, src, receiver, types):
        if len(receiver) > 1 and receiver[1].value == "(":
            end = v1._matching(receiver, 1, "(", ")")
            if end is None:
                return ""
            typ = src.aliases.get(receiver[0].value, receiver[0].value)
            i = end + 1
        else:
            typ = types.get(receiver[0].value, "")
            i = 1
        while typ and i < len(receiver):
            if receiver[i].value == "[":
                end = v1._matching(receiver, i, "[", "]")
                if end is None:
                    return ""
                if typ.strip().startswith("mapping"):
                    # Split only the first arrow so a nested value remains intact.
                    match = re.fullmatch(r"mapping\s*\([^=]*=>\s*(.*)\)", typ.strip())
                    typ = match[1].strip() if match else ""
                else:
                    match = re.fullmatch(r"(.*?)\s*\[[^\]]*\]\s*", typ)
                    typ = match[1] if match else ""
                i = end + 1
            elif receiver[i].value == "." and i + 1 < len(receiver):
                typ = src.unit.structs.get(clean(typ), {}).get(receiver[i+1].value, "")
                i += 2
            else:
                return ""
        name = clean(typ)
        return src.aliases.get(name, name)

    def dispatches(self, src, current):
        tokens = current["tokens"]
        ends = {end: start for start, end in v3.v2._delimiter_pairs(tokens).items()}
        for i in range(2, len(tokens) - 1):
            method = tokens[i]
            if tokens[i-1].value != "." or tokens[i+1].value not in {"(", "{"}:
                continue
            if not v1._IDENTIFIER.fullmatch(method.value):
                continue
            start = i - 2
            # Read an identifier / member / subscript chain or an explicit type conversion.
            while True:
                if start in ends and tokens[start].value in {")", "]"}:
                    subscript = tokens[start].value == "]"
                    start = ends[start]
                    if subscript and start > 0:
                        start -= 1
                        continue
                    if start and v1._IDENTIFIER.fullmatch(tokens[start-1].value):
                        start -= 1
                if start >= 2 and tokens[start-1].value == ".":
                    start -= 2
                else:
                    break
            receiver = tokens[start:i-1]
            types = self.state_types(src.sha, current["declaration"]) | current["types"].at(method.start)
            typ = self._receiver_type(src, receiver, types)
            if typ not in self.named:
                continue
            origins = [src] if typ in src.declarations else self.named[typ]
            parsed = v1._arguments_after(tokens, i)
            if parsed is None:
                continue
            args, _ = parsed
            possible = {}
            for origin in origins:
                for decl_sha, owner, fn, signature, returns in self.methods(origin.sha, typ):
                    if fn["name"] != method.value or fn["readonly"]:
                        continue
                    # Full interface declarations, including old abstract contract interfaces.
                    if origin.declarations[typ]["kind"] != "interface" and fn["has_body"]:
                        continue
                    ordered = ordered_args(args, fn["parameters"])
                    if ordered is not None:
                        possible.setdefault((signature, returns), (decl_sha, owner, fn, ordered))
            if len(possible) > 1 and not all(key[0] for key in possible):
                continue
            if len(possible) > 1:
                possible = {key: val for key, val in possible.items()
                            if all(can_convert(self._arg_type(src, current["declaration"], arg, types), param)
                                   for arg, param in zip(val[3], key[0][1]))}
            if len(possible) != 1:
                continue
            (signature, returns), (decl_sha, owner, fn, args) = next(iter(possible.items()))
            if signature is None:
                continue
            direct = fresh_contract(receiver, {receiver[0].value})
            direct = src.aliases.get(direct, direct)
            known_sources = [src] if direct in src.declarations else self.named.get(direct, [])
            for target in sorted(self.implementations[signature, returns],
                                 key=lambda t: (t.sha, t.index, t.contract, t.contract_source)):
                if direct and (direct != target.contract or (len(known_sources) == 1
                               and known_sources[0].sha != target.contract_source)):
                    continue
                impl = self.sources[target.sha].unit.functions[target.index]
                yield Dispatch(target, args, {
                    "binding": "explicit_new" if direct and len(known_sources) == 1 else "conditional_abi_match",
                    "receiver": "".join(t.value for t in receiver), "receiver_type": typ,
                    "abi_signature": signature[0] + "(" + ",".join(signature[1]) + ")",
                    "interface_source": decl_sha, "interface_declaration": owner, "interface_line": fn["start_line"],
                    "implementation_source": target.sha, "implementation_contract": target.contract,
                    "implementation_contract_source": target.contract_source,
                    "implementation_declaration": impl["declaration"], "implementation_line": impl["fn"]["start_line"],
                    "argument_expressions": ["".join(t.value for t in arg) for arg in args],
                    "start_offset": method.start, "line": method.line,
                })
