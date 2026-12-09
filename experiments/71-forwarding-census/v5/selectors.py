"""Prove fixed calldata prefixes for the structural candidates in experiment 71."""

from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from importlib import import_module
from pathlib import PurePosixPath
import re


abi = import_module("experiments.71-forwarding-census.v4.interface_index")
v1, v2 = abi.v1, abi.v3.v2
MAX_DERIVATION_DEPTH = 16
_STABLE_CALLS = {"if", "address", "payable", "bool", "bytes4", "bytes"}
_SOURCE_SECTION = re.compile(r"^\s*//\s*(?:File:\s*)?([\w@./+~-]+\.sol)\s*$")


@dataclass(frozen=True)
class Span:
    sha256: str
    line: int
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class Encoding:
    selector: Span
    arguments: tuple[Span, ...]


@dataclass(frozen=True)
class Prefix:
    kind: str
    value: str
    encodings: tuple[Encoding, ...] = ()
    bindings: tuple[Span, ...] = ()


@dataclass(frozen=True)
class CallProof:
    prefix: Prefix
    receiver: Span


def span(src, tokens):
    return Span(src.sha, tokens[0].line, tokens[0].start, tokens[-1].end)


def args_of(expr, opening):
    if len(expr) <= opening or expr[opening].value != "(":
        return None
    parsed = v1._split_args(expr, opening)
    return parsed[0] if parsed and parsed[1] == len(expr) - 1 else None


def basename(path):
    return re.sub(r"\.[0-9a-f]{7,64}\.sol$", ".sol", PurePosixPath(path).name)


def simple_header(src, function):
    """Verify there are no modifiers, including modifiers inherited from other files."""
    fn = function["fn"]
    header = v1._tokenize(src.text, fn["start_offset"], fn["end_offset"])
    if len(header) < 5 or header[0].value != "function" or header[2].value != "(":
        return False
    signature_end = v1._matching(header, 2, "(", ")")
    if signature_end is None:
        return False
    index = signature_end + 1
    while index < len(header):
        value = header[index].value
        if value == "{":
            return True
        if value == "returns" and index + 1 < len(header) and header[index + 1].value == "(":
            stop = v1._matching(header, index + 1, "(", ")")
            if stop is None:
                return False
            index = stop + 1
        elif value in {"external", "public", "internal", "private", "view", "pure", "constant", "payable"}:
            index += 1
        else:
            return False
    return False


def modern_virtual_rules(src):
    ranges = re.findall(r"^\s*pragma\s+solidity\s+([^;]+);", src.text, re.MULTILINE)
    return bool(ranges) and all(
        (version := re.fullmatch(r"[\^~]?\s*0\.(\d+)\.\d+", spec.strip()))
        and int(version[1]) >= 6 for spec in ranges
    )


def types_at(function, offset):
    # The shared table includes lexically recognized state declarations. Formal
    # arguments and named returns shadow those declarations.
    resolver = function["types"]
    fn = function["fn"]
    result = {**resolver.outer, **{p["name"]: p["type"] for p in fn["parameters"] + fn["returns"] if p["name"]}}
    for local in resolver.locals:
        if local.visible_from <= offset < local.visible_until:
            result[local.name] = local.type_name
    return result


def stable_window(tokens, start, stop, *, allowed, exclusive=None):
    """A fresh bytes value has a single use before the consuming expression.

    Opaque calls and repetition can invalidate that property. Refuse the proof
    even when they leave no lexical assignment to the carrier's identifier.
    """
    window = [t for t in tokens if start <= t.start < stop]
    if any(t.value in {"assembly", "for", "while", "do"} for t in window):
        return False
    if exclusive is not None and sum(t.value == exclusive for t in window) != 1:
        return False
    for index, tok in enumerate(window[:-1]):
        if not v1._IDENTIFIER.fullmatch(tok.value) or tok.start in allowed:
            continue
        next_value = window[index + 1].value
        if next_value == "(" and tok.value not in _STABLE_CALLS:
            return False
        elif next_value == "{" and tok.value not in {"else", "unchecked", "try"}:
            return False
    return True


class Analysis:
    def __init__(self, sources, provider_paths):
        self.index = abi.InterfaceIndex(sources)
        self.sources = self.index.sources
        self.provider_paths = provider_paths
        self.imports = {}
        self.providers = defaultdict(set)
        self.functions = {}
        self.by_owner = defaultdict(list)
        self.prove_call = cache(self._prove_call)
        self.lineage = cache(self._lineage)
        self.mentions = cache(self._mentions)
        for src in sources:
            self.imports[src.sha] = self.named_imports(src)
            self.index_providers(src)
            for f in src.unit.functions:
                if f["fn"]["kind"] == "function":
                    self.functions[src.sha, f["declaration"], f["fn"]["signature"]] = f
                    self.by_owner[src.sha, f["declaration"]].append(f)

    @staticmethod
    def named_imports(src):
        imports = defaultdict(list)
        pattern = r'\bimport\s*\{([^}]+)\}\s*from\s*["\']([^"\']+)["\']\s*;'
        # The original lexer strips comments and preserves strings.
        tokens = v1._tokenize(src.text)
        for index, tok in enumerate(tokens):
            if tok.value != "import":
                continue
            end = next((t.end for t in tokens[index:] if t.value == ";"), None)
            match = re.fullmatch(pattern, src.text[tok.start:end] if end else "")
            if not match:
                continue
            names, path = match.groups()
            for item in names.split(","):
                name = re.fullmatch(rf"\s*({abi.ID})(?:\s+as\s+({abi.ID}))?\s*", item)
                if name:
                    imports[name[2] or name[1]].append((name[1], basename(path)))
        return imports

    def index_providers(self, src):
        paths = {basename(p) for p in self.provider_paths.get(src.sha, ())}
        sections = [(i, basename(m[1])) for i, line in enumerate(src.text.splitlines(), 1)
                    if (m := _SOURCE_SECTION.fullmatch(line))]
        for name, declaration in src.declarations.items():
            local_paths = paths.copy()
            previous_section = next((p for i, p in reversed(sections) if i < declaration["start_line"]), None)
            if previous_section:
                local_paths.add(previous_section)
            for source_path in local_paths:
                self.providers[name, source_path].add(src.sha)

    def declaration(self, src, name):
        if name in src.declarations:
            return src.sha, name
        imported = self.imports[src.sha].get(name, [])
        if len(imported) == 1:
            original, file = imported[0]
            candidates = self.providers[original, file]
            if len(candidates) == 1:
                return next(iter(candidates)), original
        return None

    def _lineage(self, sha, owner):
        seen = {}
        pending = [(sha, owner)]
        while pending:
            here = pending.pop()
            if here in seen:
                continue
            seen[here] = None
            src = self.sources[here[0]]
            for declared in src.declarations[here[1]]["bases"]:
                target = self.declaration(src, declared.split("(")[0].strip())
                if target:
                    pending.append(target)
        return tuple(seen)

    def method(self, src, function, expr):
        """Resolve a declared external method, including a typed receiver's method."""
        if len(expr) < 3 or expr[-2].value != "." or not v1._IDENTIFIER.fullmatch(expr[-1].value):
            return None
        receiver = expr[:-2]
        method_name = expr[-1].value
        types = types_at(function, expr[0].start)
        if len(receiver) == 1:
            name = receiver[0].value
            if name == "this":
                owner = function["declaration"]
            else:
                owner = abi.clean(types[name]) if name in types else name
        else:
            # A cast fixes the contract type even when its address operand is dynamic.
            address = args_of(receiver, 1)
            if receiver[0].value in types or address is None or len(address) != 1:
                return None
            owner = receiver[0].value
        definition = self.declaration(src, owner)
        if definition is None:
            return None
        methods = [m for m in self.index.methods(*definition) if m[2]["name"] == method_name]
        if len(methods) != 1 or methods[0][3] is None:
            return None
        name, parameters = methods[0][3]
        return Prefix("abi_method", f"{name}({','.join(parameters)})")

    def _prove_call(self, sha, owner, signature, offset):
        item = self.functions.get((sha, owner, signature))
        if item is None:
            return None
        site = next((c for c in item["calls"] if c["start_offset"] == offset and c["kind"] == "call"), None)
        if site is None or not site["target_tokens"] or not site["data_expr"]:
            return None
        src = self.sources[sha]
        if not stable_window(item["tokens"], site["target_tokens"][0].start, site["data_expr"][0].start,
                             allowed={offset}):
            return None
        result = self.prove(src, item, site["data_expr"], site["end_offset"], {offset}, (), False)
        return CallProof(result, span(src, site["target_tokens"])) if result else None

    def prove(self, src, function, expr, stop, allowed, trail, selector):
        if not expr or len(trail) >= MAX_DERIVATION_DEPTH:
            return None
        key = (src.sha, expr[0].start, stop, selector)
        if key in trail:
            return None
        trail = (*trail, key)
        if len(expr) == 1:
            word = expr[0].value
            if selector and re.fullmatch(r"0[xX][\da-fA-F]{8}", word):
                return Prefix("literal", word.lower())
            if v1._IDENTIFIER.fullmatch(word):
                return self.carrier(src, function, expr[0], stop, allowed, trail, selector)
            return None
        if selector:
            if len(expr) > 2 and [t.value for t in expr[-2:]] == [".", "selector"]:
                return self.method(src, function, expr[:-2])
            cast = args_of(expr, 1) if expr[0].value == "bytes4" else None
            return self.prove(src, function, cast[0], stop, allowed, trail, True) if cast and len(cast) == 1 else None
        if len(expr) > 3 and [t.value for t in expr[:2]] == ["abi", "."]:
            if "abi" in types_at(function, expr[0].start) or self.index.named.get("abi") or self.declaration(src, "abi"):
                return None
            arguments = args_of(expr, 3)
            if arguments:
                first, *rest = arguments
                mode = expr[2].value
                proof = None
                if mode == "encodeCall" and len(rest) == 1:
                    proof = self.method(src, function, first)
                elif mode == "encodeWithSelector":
                    proof = self.prove(src, function, first, stop, allowed | {expr[2].start}, trail, True)
                elif mode == "encodeWithSignature" and len(first) == 1 and first[0].value.startswith("STRING:"):
                    proof = Prefix("signature_literal", src.text[first[0].start:first[0].end])
                if proof:
                    encoding = Encoding(span(src, first), tuple(span(src, x) for x in rest if x))
                    return Prefix(proof.kind, proof.value, (encoding,), proof.bindings)
            return None
        args = args_of(expr, 1)
        if args is not None and v1._IDENTIFIER.fullmatch(expr[0].value):
            return self.helper_return(src, function, expr[0], args, trail)
        return None

    def carrier(self, src, function, use, stop, allowed, trail, selector):
        tokens = function["tokens"]
        closes = v2._delimiter_pairs(tokens)
        prefix_type = "bytes4" if selector else "bytes"
        for index, token in enumerate(tokens):
            if token.start >= use.start:
                break
            if token.value != prefix_type or (index and tokens[index - 1].value not in {";", "{", "}"}):
                continue
            name = index + (1 if selector else 2)
            if not selector and (index + 1 >= len(tokens) or tokens[index + 1].value != "memory"):
                continue
            if name + 1 >= len(tokens) or [t.value for t in tokens[name:name + 2]] != [use.value, "="]:
                continue
            end = v2._statement_end(tokens, name + 2, closes)
            if end is None or tokens[end].end > use.start:
                continue
            enclosing = min((b for a, b in closes.items() if a < index < b and tokens[a].value == "{"),
                            default=len(tokens))
            if enclosing < len(tokens) and stop > tokens[enclosing].start:
                return None
            if not stable_window(tokens, tokens[end].end, stop, allowed=allowed, exclusive=use.value):
                return None
            proof = self.prove(src, function, tokens[name + 2:end], stop, allowed, trail, selector)
            if proof:
                return Prefix(proof.kind, proof.value, proof.encodings,
                              (*proof.bindings, span(src, tokens[index:end + 1])))
            return None
        if not stable_window(tokens, 0, stop, allowed=allowed, exclusive=use.value):
            return None
        fn = function["fn"]
        if fn["visibility"] != "private" or not simple_header(src, function):
            return None
        positions = [i for i, p in enumerate(fn["parameters"]) if p["name"] == use.value
                     and abi.clean(p["type"]) == prefix_type]
        return self.private_parameter(src, function, positions[0], trail, selector) if len(positions) == 1 else None

    def _mentions(self, sha, name):
        return tuple(t for t in v1._tokenize(self.sources[sha].text) if t.value == name)

    def private_parameter(self, src, function, position, trail, selector):
        fn = function["fn"]
        proofs = []
        owners = self.by_owner[src.sha, function["declaration"]]
        for occurrence in self.mentions(src.sha, fn["name"]):
            if fn["start_offset"] < occurrence.start < function["tokens"][0].start:
                continue
            caller = next((f for f in owners if f["fn"]["start_offset"] < occurrence.start < f["fn"]["end_offset"]), None)
            if caller is None:
                return None
            tokens = caller["tokens"]
            index = next((i for i, t in enumerate(tokens) if t.start == occurrence.start), -1)
            if index < 0 or (index and tokens[index - 1].value == "."):
                return None
            site = v1._arguments_after(tokens, index)
            actuals = abi.ordered_args(site[0], fn["parameters"]) if site else None
            if actuals is None or not actuals[position]:
                return None
            actual = actuals[position]
            proof = self.prove(src, caller, actual, tokens[site[1]].end, {occurrence.start}, trail, selector)
            if proof is None:
                return None
            # Other arguments run in the same frame and may alias the carrier.
            approved = {occurrence.start}
            if len(actual) > 3 and [t.value for t in actual[:2]] == ["abi", "."]:
                # This exact expression has already been resolved to a built-in encoder.
                approved.add(actual[2].start)
            if not stable_window(tokens, occurrence.start, tokens[site[1]].end, allowed=approved):
                return None
            proofs.append(Prefix(proof.kind, proof.value, proof.encodings,
                                 (*proof.bindings, span(src, actual))))
        return self.agree(proofs)

    def helper_return(self, src, caller, name, args, trail):
        types = types_at(caller, name.start)
        if name.value in types:
            return None
        choices = [(sha, fn) for sha, owner in self.lineage(src.sha, caller["declaration"])
                   for fn in self.by_owner[sha, owner] if fn["fn"]["name"] == name.value
                   and len(fn["fn"]["parameters"]) == len(args)
                   and (fn["fn"]["visibility"] != "private" or
                        (sha, owner) == (src.sha, caller["declaration"]))]
        if len(choices) != 1:
            return None
        sha, helper = choices[0]
        source = self.sources[sha]
        fn = helper["fn"]
        if (fn["visibility"] != "private" and (fn["visibility"] not in {"internal", "public"}
             or not modern_virtual_rules(source))) or not simple_header(source, helper):
            return None
        if len(fn["returns"]) != 1 or abi.clean(fn["returns"][0]["type"]) != "bytes":
            return None
        if any(len(a) != 1 or abi.clean(types.get(a[0].value, "")) != abi.clean(p["type"])
               for a, p in zip(args, fn["parameters"])):
            return None
        tokens = helper["tokens"]
        closes = v2._delimiter_pairs(tokens)
        returns = [(i, v2._statement_end(tokens, i + 1, closes))
                   for i, token in enumerate(tokens) if token.value == "return"]
        if (not returns or returns[-1][1] != len(tokens) - 1
            or any(tokens[a].value == "{" and a < returns[-1][0] < b for a, b in closes.items())
            or any(t.value == "assembly" for t in tokens)):
            return None
        last_start = returns[-1][0]
        if last_start > 0 and tokens[last_start - 1].value not in {";", "}"}:
            return None
        proofs = []
        for start, end in returns:
            if end is None:
                return None
            proof = self.prove(source, helper, tokens[start + 1:end], tokens[end].end, set(), trail, False)
            if proof is None:
                return None
            proofs.append(proof)
        proof = self.agree(proofs)
        if proof:
            return Prefix(proof.kind, proof.value, proof.encodings, (*proof.bindings, span(src, [name])))
        return None

    @staticmethod
    def agree(proofs):
        values = {(p.kind, p.value) for p in proofs}
        if len(values) != 1:
            return None
        kind, value = values.pop()
        return Prefix(kind, value, tuple(dict.fromkeys(s for p in proofs for s in p.encodings)),
                      tuple(dict.fromkeys(s for p in proofs for s in p.bindings)))
