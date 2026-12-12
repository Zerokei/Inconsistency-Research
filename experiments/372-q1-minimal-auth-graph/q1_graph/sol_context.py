"""Read-only, lexical source index for the two Q1 presentation views.

Token offsets identify definitions even on a shared line. Only files supplied by
the scenario are indexed. Calls describe source relationships, not execution.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import posixpath
import re
import tokenize
from bisect import bisect_left, bisect_right
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


_IDENT = r"[A-Za-z_$][A-Za-z_$0-9]*"
_TOKEN = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|"(?:\\[\s\S]|[^"\\])*(?:"|\Z)|"""
    r"""'(?:\\[\s\S]|[^'\\])*(?:'|\Z)|"""
    + _IDENT
    + r"|0x[\da-fA-F_]+|[0-9][\d_]*|==|!=|>=|<=|&&|\|\||=>|\+=|-=|[^\s]"
)
_DECL = {"function", "modifier", "constructor", "fallback", "receive"}
_QUALIFIERS = set(
    "public internal private external payable pure view constant virtual override returns".split()
)
_TYPES = re.compile(r"(?:u?int(?:\d+)?|bytes(?:\d+)?|address|bool|string|payable|type)")
_BUILTINS = set(
    "if else try catch do while for require assert revert unchecked return returns mapping abi "
    "keccak256 sha256 ripemd160 ecrecover addmod mulmod blockhash gasleft "
    "selfdestruct assert type new assembly".split()
)
_GUARDS = {"if", "require", "revert", "assert", "==", "!=", ">=", "<=", ">", "<", "&&", "||"}
_ASSET_OPS = {
    "transfer",
    "transferFrom",
    "safeTransfer",
    "safeTransferFrom",
    "approve",
    "permit",
    "send",
    "mint",
    "burn",
    "ecrecover",
    "recoverOrIsValidSignature",
    "isValidSignature",
}
_FOLD = "未命中形式化事实或关键授权、资金路径，可手动展开"


def safe_file(root, value, suffix, *, relative_only=True):
    if not isinstance(value, str) or not value:
        return None
    relative = Path(value)
    if relative_only and (relative.is_absolute() or ".." in relative.parts or relative.suffix != suffix):
        return None
    try:
        path = (root / relative).resolve(strict=True)
        if path.is_relative_to(root) and path.suffix == suffix and path.is_file():
            return path
    except (ValueError, RuntimeError, OSError):
        pass
    return None


@dataclass(eq=False)
class Function:
    src: Source
    owner: str
    kind: str
    name: str
    first: int
    body: int
    last: int
    params: tuple
    param_names: tuple
    modifiers: tuple

    @property
    def fn_id(self):
        return f"{self.src.file}:{self.src.offsets[self.first]}:{self.owner}.{self.name}"

    @property
    def start_line(self):
        return self.src.numbers[self.first]

    @property
    def end_line(self):
        return self.src.numbers[self.last]

    @property
    def signature(self):
        return self.src.slice(self.first, self.body - 1)

    @property
    def modifiers_used(self):
        return [self.src.words[i] for i in self.modifiers]


class Source:
    def __init__(self, file, raw):
        self.file = file
        self.text = raw.replace("\r\n", "\n").replace("\r", "\n")
        self.lines = self.text.splitlines()
        self.line_offsets = [0] + [m.end() for m in re.finditer("\n", self.text)]
        self.in_comment = [False] * len(self.lines)
        self.offsets, self.numbers, self.words = [], [], []
        stack, self.pair = [], {}
        for match in _TOKEN.finditer(self.text):
            word = match[0]
            line = bisect_right(self.line_offsets, match.start())
            if word.startswith("/*"):
                for n in range(line, bisect_left(self.line_offsets, match.end())):
                    self.in_comment[n] = True
                continue
            if word.startswith("//"):
                continue
            i = len(self.words)
            self.offsets.append(match.start())
            self.numbers.append(line)
            self.words.append(word)
            if word in ("(", "{", "["):
                stack.append((word, i))
            elif word in (")", "}", "]") and stack:
                opening, pos = stack.pop()
                if (opening, word) in (("(", ")"), ("{", "}"), ("[", "]")):
                    self.pair[pos], self.pair[i] = i, pos
                else:
                    stack.clear()
        self.functions = []
        self.owners, self.bases, self.using, self.aliases = {}, {}, defaultdict(list), {}
        self.imports = {}
        self.non_calls = set()
        self.state_types = defaultdict(dict)
        self.declarations = defaultdict(list)
        self.owner_ranges = {}
        self._scope(0, len(self.words), "")
        self.starts = [fn.start_line for fn in self.functions]
        self.ends = [fn.end_line for fn in self.functions]

    def slice(self, first, last):
        return self.text[self.offsets[first] : self.offsets[last] + len(self.words[last])]

    def top(self, start, end):
        """Indices at one delimiter level, including the start of nested groups."""
        while start < end:
            yield start
            start = max(start, self.pair.get(start, start)) + 1

    def args(self, first, last):
        if first == last:
            return []
        cuts = [i for i in self.top(first, last) if self.words[i] == ","]
        return list(zip([first] + [i + 1 for i in cuts], cuts + [last]))

    def _scope(self, start, end, owner):
        w = self.words
        i = start
        while i < end:
            word = w[i]
            if word in ("contract", "library", "interface") and not owner and i + 1 < end:
                body = next((j for j in self.top(i + 2, end) if w[j] in ("{", ";")), end)
                if body in self.pair and w[body] == "{":
                    name = w[i + 1]
                    self.owners[name] = word
                    self.owner_ranges[name] = (self.numbers[i], self.numbers[self.pair[body]])
                    self.bases[name] = (
                        [
                            "".join(w[a : next((j for j in range(a, b) if w[j] == "("), b)])
                            for a, b in self.args(i + 3, body)
                        ]
                        if w[i + 2] == "is"
                        else []
                    )
                    self._scope(body + 1, self.pair[body], name)
                    i = self.pair[body] + 1
                    continue
            elif word in _DECL:
                next_i = self._definition(i, end, owner)
                if next_i:
                    i = next_i
                    continue
            elif word in ("event", "error", "struct", "enum", "type") and i + 1 < end:
                self.non_calls.add(w[i + 1])
            elif word in ("import", "using"):
                last = next((j for j in self.top(i + 1, end) if w[j] == ";"), end)
                if word == "using" and "for" in w[i:last]:
                    at = w.index("for", i, last)
                    self.using[owner].append(("".join(w[i + 1 : at]), "".join(w[at + 1 : last])))
                elif word == "import":
                    path = next((s[1:-1] for s in w[i:last] if s.startswith(("'", '"'))), "")
                    for j in range(i + 1, last):
                        if w[j] == "as" and j + 1 < last:
                            self.aliases[w[j + 1]] = w[j - 1]
                            self.imports[w[j + 1]] = path
                        elif re.fullmatch(_IDENT, w[j]) and w[j] not in {"from", "as"}:
                            self.imports.setdefault(w[j], path)
                i = last + 1
                continue
            if owner and re.fullmatch(_IDENT, word) and i + 1 < end and w[i + 1] in (";", "="):
                declared = _simple_type(self, i)
                self.state_types[owner][word] = declared
            i = max(i, self.pair.get(i, i)) + 1

    def _definition(self, first, end, owner):
        w = self.words
        kind = name = w[first]
        i = first + 1
        if i >= end:
            return
        if kind in ("function", "modifier"):
            if w[i] == "(" and kind == "function":
                name = kind = "fallback"
            elif re.fullmatch(_IDENT, w[i]):
                name = w[i]
                i += 1
                if name == owner and kind == "function":
                    kind = "constructor"
            else:
                return
        params, names = [], []
        if i < end and w[i] == "(" and i in self.pair:
            close = self.pair[i]
            for a, b in self.args(i + 1, close):
                parts = [s for s in w[a:b] if s not in ("memory", "calldata", "storage", "payable")]
                if len(parts) >= 2 and re.fullmatch(_IDENT, parts[-1]) and parts[-2] != ".":
                    names.append(parts.pop())
                else:
                    names.append(None)
                params.append("".join(parts))
            i = close + 1
        elif kind != "modifier":
            return
        modifiers = []
        for j in self.top(i, end):
            if w[j] in (";", "="):
                if w[j] == ";" and kind == "function":
                    self.declarations[owner, name].append(tuple(params))
                return j + 1 if w[j] == ";" else None
            if w[j] == "{":
                if j not in self.pair:
                    return
                self.functions.append(
                    Function(
                        self,
                        owner,
                        kind,
                        name,
                        first,
                        j,
                        self.pair[j],
                        tuple(params),
                        tuple(names),
                        tuple(modifiers),
                    )
                )
                return self.pair[j] + 1
            if re.fullmatch(_IDENT, w[j]) and w[j] not in _QUALIFIERS:
                modifiers.append(j)

    def enclosing(self, line):
        return self.functions[bisect_left(self.ends, line) : bisect_right(self.starts, line)]

    def line_tokens(self, start, end):
        return self.words[bisect_left(self.numbers, start) : bisect_right(self.numbers, end)]


@lru_cache(maxsize=24)
def _parsed(path, digest, relative, raw):
    # Immutable bytes bind the cache entry and parser to the same file snapshot.
    return Source(relative, raw.decode("utf-8"))


def _source(path, root, expected):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected and expected != digest:
        return None
    return _parsed(path, digest, path.relative_to(root).as_posix(), raw)


_REF = re.compile(r"(.+\.sol):L?(\d{1,10})(?:[-–]L?(\d{1,10}))?")
_NUM = r"\d{1,10}(?:\s*[-–—]\s*L?\d{1,10})?"
_COMMENT_REF = re.compile(
    r"(?:(?P<file>[\w./@-]+\.sol)\s*[:：]\s*|(?:^#\s*|第\s*|见\s*|指定路径[，,]\s*|\bL(?=\d)))"
    rf"(?P<lines>L?{_NUM}(?:\s*[,，、]\s*L?{_NUM})*)(?![a-zA-Z0-9_])"
)


def _registered(case, root, script):
    if not script or script.parent.name != "extracted":
        return None
    registry = script.parent.parent / "benchmark_registry.json"
    if not registry.is_file():
        return None
    path = safe_file(root, registry.relative_to(root).as_posix(), ".json")
    if path:
        try:
            registry = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError, RecursionError):
            return {}
        rows = registry.get("cases", []) if isinstance(registry,dict) else []
        if not isinstance(rows,list):
            return {}
        for row in rows:
            if (
                isinstance(row,dict) and row.get("case_id") == case.get("case_id")
                and row.get("extracted_py") == script.relative_to(root).as_posix()
            ):
                files = row.get("source_files")
                hashes = row.get("source_sha256")
                aliases = row.get("file_map",{})
                if (isinstance(files, list) and isinstance(hashes,dict) and isinstance(aliases,dict)
                    and all(isinstance(p,str) and isinstance(hashes.get(p),str) and
                            re.fullmatch(r"[0-9a-f]{64}",hashes[p]) for p in files)
                    and all(isinstance(v,str) and v in files for v in aliases.values())):
                    return {"source_files":files,"source_sha256":hashes,"file_map":aliases}
                return {}
    return {}  # A registered experiment with a mismatched case cannot supply anchors.


def _literal_calls(script):
    """Read literal builder statements; comments on adjacent statements never transfer."""
    try:
        raw = script.read_text(encoding="utf-8")
        tree = ast.parse(raw)
        comments = {
            tok.start[0]: tok
            for tok in tokenize.generate_tokens(io.StringIO(raw).readline)
            if tok.type == tokenize.COMMENT
        }
    except (OSError, ValueError, SyntaxError, tokenize.TokenError, RecursionError):
        return []
    build = next((f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "build_case"), None)
    result = []
    scope = build or tree
    assignments = defaultdict(int)
    for node in ast.walk(scope):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            assignments[node.id] += 1
    literals = {}
    for stmt in scope.body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Constant):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and assignments[target.id] == 1:
                    literals[target.id] = stmt.value
        if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
            continue
        call = stmt.value
        if not (
            isinstance(call.func, ast.Attribute)
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == "b"
            and call.func.attr in {"require_eq", "require_neq", "require_flag"}
        ):
            continue
        op = call.func.attr.removeprefix("require_")
        fields = ("name", "expected") if op == "flag" else ("lhs", "rhs")
        args = list(zip(fields, call.args)) + [(kw.arg, kw.value) for kw in call.keywords]
        args = [(k, literals.get(v.id) if isinstance(v, ast.Name) else v) for k, v in args]
        if len(call.args) > 2 or any(k not in fields or not isinstance(v, ast.Constant) for k, v in args):
            continue
        obj = {k: v.value for k, v in args}
        if op == "flag":
            obj.setdefault("expected", True)
        if set(obj) != set(fields):
            continue
        comment = []
        for n in range(call.lineno, call.end_lineno + 1):
            tok = comments.get(n)
            if tok and (
                n < call.end_lineno
                or not tok.line.encode("utf-8")[
                    call.end_col_offset : len(tok.line[: tok.start[1]].encode("utf-8"))
                ].strip()
            ):
                comment.append(tok.string)
        result.append((dict(op=op, **obj), comment))
    return result


class Scene:
    def __init__(self, case, root):
        self.sources = {}
        self.paths = {}
        self.script = safe_file(root, case.get("extracted_script"), ".py")
        row = _registered(case, root, self.script)
        if row == {}:
            self.script = None
        refs = case.get("source_refs", [])
        self.frames = case.get("execution_context", {}).get("frames", [])
        paths = [
            m[1]
            for ref in [
                *(refs if isinstance(refs, list) else []),
                *(f["source_ref"] for f in self.frames),
                *(f.get("source_ref") for f in case["facts"]),
                *(c.get("source_ref") for c in case.get("path_constraints", [])),
            ]
            if isinstance(ref, str) and (m := _REF.fullmatch(ref))
        ]
        if row:
            names = row["source_files"]
            hashes = row["source_sha256"]
            if any(name not in names for name in paths):
                self.script = None
            else:
                paths.extend(names)
        else:
            hashes = {}
            declared = case.get("source_files", [])
            if isinstance(declared, list):
                paths.extend(name for name in declared if isinstance(name, str))
        for name in dict.fromkeys(paths):
            path = safe_file(root, name, ".sol")
            if path:
                try:
                    src = _source(path, root, hashes.get(name))
                except (OSError, UnicodeError):
                    continue
                if src:
                    self.sources[src.file] = src
                    self.paths[name] = src.file
        self.declared_files = set(paths)
        self.file_map = (row or {}).get("file_map", {})
        self.defs = defaultdict(list)
        self.owners = defaultdict(list)
        for src in self.sources.values():
            for owner in src.owners:
                self.owners[owner].append((src, owner))
            for fn in src.functions:
                self.defs[src, fn.owner, fn.name].append(fn)

    def location(self, ref):
        m = _REF.fullmatch(ref) if isinstance(ref, str) else None
        if m and (path := self.paths.get(m[1],m[1])) in self.sources:
            start, end = int(m[2]), int(m[3] or m[2])
            if 1 <= start <= end <= len(self.sources[path].lines):
                return (path, start, end)

    def comment_locations(self, comments):
        spans = []
        for comment in comments:
            for m in _COMMENT_REF.finditer(comment):
                name = m["file"]
                if name:
                    if name in self.file_map or name in self.declared_files:
                        paths = [self.file_map.get(name, name)]
                    else:
                        paths = [p for p in self.declared_files if p.endswith("/" + name)]
                else:
                    paths = list(self.declared_files)
                if len(paths) != 1:
                    continue
                for segment in re.split(r"\s*[,，、]\s*", m["lines"]):
                    nums = re.findall(r"\d+", segment)
                    span = self.location(f"{paths[0]}:{nums[0]}-{nums[-1]}")
                    if span and span not in spans:
                        spans.append(span)
        return spans

    def owner(self, src, name):
        components = name.split(".")
        alias = components[0]
        name = components[-1] if len(components) > 1 else src.aliases.get(alias, alias)
        if name in src.owners:
            return src, name
        candidates = self.owners.get(name, [])
        imported = src.imports.get(alias)
        if imported:
            local = posixpath.normpath(posixpath.join(posixpath.dirname(src.file),imported))
            exact = [
                item
                for item in candidates
                if (item[0].file == local or item[0].file.endswith("/" + imported))
            ]
            if len(exact) == 1:
                return exact[0]
            return None
        if len(candidates) == 1:
            return candidates[0]

    def lineage(self, owner):
        """Solidity C3 linearization with rightmost direct base first."""
        memo = {}

        def linear(key, seen):
            if key in memo:
                return memo[key]
            if key in seen:
                return []
            src, name = key
            bases = [self.owner(src, b) for b in reversed(src.bases.get(name, []))]
            bases = [b for b in bases if b]
            queues = [linear(b, seen | {key})[:] for b in bases] + [bases[:]]
            order = [key]
            while any(queues):
                head = next((q[0] for q in queues if q and not any(q[0] in t[1:] for t in queues)), None)
                if not head:
                    return [key]
                order.append(head)
                for q in queues:
                    if q and q[0] == head:
                        q.pop(0)
            memo[key] = order
            return order

        return linear(owner, set())

    def entry(self, case):
        refs = case.get("source_refs") or []
        ref = self.location(refs[0]) if isinstance(refs, list) and refs else None
        desc = case.get("entry")
        desc = desc.split("->")[0] if isinstance(desc, str) else ""
        symbol = re.search(rf"(?:(?P<owner>{_IDENT})\.)?(?P<name>{_IDENT})(?=\s*(?:\(|$))", desc)
        anchor = re.search(r"(?:第\s*|\bL)(\d{1,10})", desc)
        if ref:
            candidates = self.sources[ref[0]].enclosing(ref[1])
        else:
            candidates = [
                fn
                for src in self.sources.values()
                for fn in src.functions
                if symbol and (not anchor or fn.start_line <= int(anchor[1]) <= fn.end_line)
            ]
        if symbol:
            candidates = [fn for fn in candidates if fn.name == symbol["name"]]
            if anchor:
                candidates = [fn for fn in candidates if fn.start_line <= int(anchor[1]) <= fn.end_line]
            signature = re.match(r"\s*\(([^()]*)\)", desc[symbol.end() :])
            if signature and signature[1].isascii():
                types = [p.strip().split()[0] for p in signature[1].split(",") if p.strip()]
                candidates = [
                    fn
                    for fn in candidates
                    if len(types) == len(fn.params)
                    and all(_same_type(a, b) for a, b in zip(types, fn.params))
                ]
            elif signature and not signature[1]:
                candidates = [fn for fn in candidates if not fn.params]
            if symbol["owner"]:
                candidates = [
                    fn
                    for fn in candidates
                    if (owner := self.owner(fn.src, symbol["owner"]))
                    and (fn.src, fn.owner) in self.lineage(owner)
                ]
        if len(candidates) != 1:
            return (
                None,
                None,
                "入口位置未对应唯一的有体函数定义" if self.sources else "没有可读取的同场景 Solidity 源码",
            )
        fn = candidates[0]
        dynamic = (fn.src, fn.owner)
        if symbol and symbol["owner"]:
            requested = self.owner(fn.src, symbol["owner"])
            if requested and dynamic in self.lineage(requested):
                dynamic = requested
            elif requested:
                return None, None, "入口合约与源码位置不一致"
        return fn, dynamic, None


def _constraint_spans(scene, constraints):
    literal = _literal_calls(scene.script) if scene.script else []
    # Unique expressions survive insertions/deletions. Repeated expressions need
    # an unchanged ordered list to distinguish otherwise identical occurrences.
    normalized = [{k: v for k, v in c.items() if k != "source_ref"} for c in constraints]
    for c in normalized:
        if c.get("op") == "flag":
            c.setdefault("expected", True)
    unchanged = normalized == [obj for obj, _ in literal]
    for index, condition in enumerate(constraints):
        if "source_ref" in condition:
            span = scene.location(condition["source_ref"])
            yield [span] if span else []
            continue
        choices = [comments for obj, comments in literal if obj == normalized[index]]
        if unchanged:
            yield scene.comment_locations(literal[index][1])
        elif len(choices) == 1 and normalized.count(normalized[index]) == 1:
            yield scene.comment_locations(choices[0])
        else:
            yield []


def _simple_type(src, pos):
    """Type of a declared identifier or cast, including Lib.Struct parameters."""
    w = src.words
    end = pos - 1
    while end >= 0 and w[end] in (_QUALIFIERS | {"memory", "calldata", "storage", "immutable"}):
        end -= 1
    if end < 0 or not re.fullmatch(_IDENT, w[end]) or w[end] in _BUILTINS:
        return ""
    start = end
    while start >= 2 and w[start - 1] == "." and re.fullmatch(_IDENT, w[start - 2]):
        start -= 2
    return "".join(w[start : end + 1])


def _types(fn):
    src, types = fn.src, {}
    for i in range(fn.first + 1, fn.last):
        word = src.words[i]
        if re.fullmatch(_IDENT, word):
            t = _simple_type(src, i)
            if t and t not in (_QUALIFIERS | {"function", "modifier", "emit", "delete", "else"}):
                types[word] = t
    return types


def _same_type(a, b):
    def key(t):
        return {"uint": "uint256", "int": "int256"}.get(t, t).split(".")[-1]

    return key(a) == key(b)


def _choose(fns, arg_types, names=()):
    candidates = [fn for fn in fns if len(fn.params) == len(arg_types)]
    if names:
        candidates = [fn for fn in candidates if set(fn.param_names) == set(names)]
    if len(candidates) > 1:
        candidates = [
            fn
            for fn in candidates
            if all(
                not actual or _same_type(actual, formal)
                for actual, formal in zip(
                    arg_types, [fn.params[fn.param_names.index(k)] for k in names] if names else fn.params
                )
            )
        ]
    return candidates


def _dispatch(scene, fn, lineage, name, recv, receiver_type, arg_types, named, modifier):
    src = fn.src
    lexical = (src, fn.owner)
    search = lineage if lexical in lineage else scene.lineage(lexical)
    kind = "modifier" if modifier else "internal"
    if recv == "super":
        direct = src.bases.get(fn.owner, [])
        if direct and scene.owner(src, direct[-1]) is None:
            return "unresolved", None, "super 的优先基类缺少源码"
        search = search[search.index(lexical) + 1 :]
    elif recv:
        explicit = scene.owner(src, recv)
        if explicit and explicit[0].owners[explicit[1]] == "library":
            search, kind = [explicit], "library"
        elif explicit and explicit in search:
            search = scene.lineage(explicit)
        else:
            libs = []
            for scope in (fn.owner, ""):
                for lib, target in src.using[scope]:
                    if target != "*" and not (receiver_type and _same_type(receiver_type, target)):
                        continue
                    owner = scene.owner(src, lib)
                    if owner and scene.defs.get((*owner, name)):
                        libs.append(owner)
            if libs:
                options = [f for owner in dict.fromkeys(libs) for f in scene.defs[*owner, name]]
                options = _choose(options, [receiver_type, *arg_types])
                if len(options) == 1:
                    return "library", options[0], "using 声明与库形参对应"
                return "unresolved", None, "库成员调用缺少唯一匹配的重载"
            if (
                receiver_type
                and _TYPES.fullmatch(receiver_type)
                and receiver_type not in {"address", "payable"}
            ):
                return "unresolved", None, "缺少该值类型的库扩展定义"
            if recv == "this" or receiver_type or explicit:
                return "external_boundary", None, "跨合约调用目标（需实例绑定）"
            return "unresolved", None, "缺少接收方类型或库定义"
    elif not modifier:
        # Private functions bind lexically; ordinary bare calls include file-level functions.
        private = [
            f for f in scene.defs.get((*lexical, name), ()) if "private" in f.src.words[f.first : f.body]
        ]
        bound = _choose(private, arg_types, named)
        if len(bound) == 1:
            return kind, bound[0], "当前合约的私有定义"
        search = [*search, (src, "")]
    visible = {}
    for scope in search:
        for target in scene.defs.get((*scope, name), ()):
            if (target.kind == "modifier") != modifier:
                continue
            if scope != lexical and "private" in target.src.words[target.first : target.body]:
                continue
            visible.setdefault(target.params, target)
    options = _choose(visible.values(), arg_types, named)
    if len(options) == 1:
        return kind, options[0], "源码声明、作用域与实参对应"
    return "unresolved", None, "多个可行重载" if len(options) > 1 else "当前场景缺少匹配的定义"


@dataclass
class Call:
    i: int
    end: int
    line: int
    expr: str
    label: str
    receiver_type: str
    arg_types: tuple
    name: str
    kind: str
    target: Function | None
    reason: str
    relevance: str | None = None
    feeds_return: bool = False


def _calls(scene, fn, lineage):
    src, w = fn.src, fn.src.words
    types = _types(fn)
    scopes = lineage if (src, fn.owner) in lineage else scene.lineage((src, fn.owner))
    for scope_src, owner in scopes:
        for name, t in scope_src.state_types.get(owner, {}).items():
            types.setdefault(name, t)
    i = fn.first
    mods = set(fn.modifiers)
    results = []
    while i < fn.last:
        word = w[i]
        if word == "assembly":
            brace = next((j for j in range(i + 1, fn.last) if w[j] == "{"), fn.last)
            i = src.pair.get(brace, fn.last) + 1
            continue
        idx = i
        i += 1
        if (
            not re.fullmatch(_IDENT, word)
            or idx <= fn.body
            and idx not in mods
            or idx not in mods
            and w[i] not in ("(", "{")
        ):
            continue
        opening = i
        if opening in src.pair and w[opening] == "{":
            opening = src.pair[opening] + 1
        has_args = opening in src.pair and w[opening] == "("
        if not has_args and idx not in mods:
            continue
        last = src.pair[opening] if has_args else idx
        arg_ranges = src.args(opening + 1, last) if has_args else []
        named = []
        if len(arg_ranges) == 1 and w[opening + 1] == "{":
            fields = src.args(opening + 2, last - 1)
            named = [w[a] for a, b in fields if a + 1 < b and w[a + 1] == ":"]
            arg_ranges = [(a + 2, b) for a, b in fields]
        arg_types = [
            types.get(w[a], "")
            if b == a + 1
            else (w[a] if a + 1 < b and w[a + 1] == "(" and _TYPES.fullmatch(w[a]) else "")
            for a, b in arg_ranges
        ]
        recv, receiver_type, start = "", "", idx
        if w[idx - 1] == "." and idx >= 2:
            start = idx - 2
            if w[start] == ")" and start in src.pair:
                begin = src.pair[start] - 1
                if begin >= fn.body and re.fullmatch(_IDENT, w[begin]):
                    if (
                        w[begin] in scene.owners
                        or w[begin] in src.imports
                        or w[begin] in types.values()
                        or _TYPES.fullmatch(w[begin])
                    ):
                        receiver_type = w[begin]
                    start = begin
            elif start >= 2 and w[start - 1] == "." and w[start - 2] != ")":
                start -= 2
            recv = src.slice(start, idx - 2)
            receiver_type = receiver_type or types.get(recv, "")
            if recv in ("abi", "bytes", "string") or (recv.startswith("type(")):
                continue
        elif (
            word in _BUILTINS
            or _TYPES.fullmatch(word)
            or word in src.non_calls
            or word in scene.owners
            or w[idx - 1] in ("emit", "revert", "new")
            or (last + 1 < fn.last and w[last + 1] == "." and word in types.values())
        ):
            continue
        kind, target, reason = _dispatch(
            scene, fn, lineage, word, recv, receiver_type, arg_types, named, idx in mods
        )
        results.append(
            Call(
                idx,
                last,
                src.numbers[idx],
                src.slice(start, last),
                src.slice(start, idx),
                receiver_type,
                tuple(arg_types),
                word,
                kind,
                target,
                reason,
            )
        )
    return results


def _result_uses(fn, calls):
    """Trace a call result into a guard or asset operation inside the same body.

    Follow simple assignments until overwritten. Use enclosing argument spans,
    so a helper in the body of an if is distinct from a helper in its condition.
    """
    src, w = fn.src, fn.src.words
    consumers = [
        (i + 1, src.pair[i + 1])
        for i in range(fn.body, fn.last - 1)
        if w[i] in {"if", "require", "assert", "while", "ecrecover"} and w[i + 1] == "(" and i + 1 in src.pair
    ]
    consumers.extend(
        (c.i, c.end) for c in calls if c.kind in ("library", "external_boundary") and c.name in _ASSET_OPS
    )
    returns = [(i,next((j for j in range(i+1,fn.last) if w[j] == ";"),fn.last))
               for i in range(fn.body,fn.last) if w[i] == "return"]
    for call in calls:
        if not call.target or call.kind == "modifier":
            continue
        call.feeds_return = any(a < call.i < b for a,b in returns)
        if any(a < call.i < b for a, b in consumers):
            call.relevance = "返回值用于守卫、验签或资产操作的实参"
            continue
        ix = call.i - 1
        while ix > fn.body and w[ix] not in (";", "{", "}", "="):
            ix -= 1
        if w[ix] != "=" or not re.fullmatch(_IDENT, w[ix - 1]):
            continue
        tracked = {w[ix - 1]}
        stmt = call.end + 1
        for j in range(call.end + 1, fn.last):
            if w[j] in (";", "{", "}"):
                stmt = j + 1
            if w[j] in tracked and any(a < j < b for a, b in consumers):
                call.relevance = f"返回值 {w[ix - 1]} 用于守卫、验签或资产操作"
                break
            if w[j] in tracked and any(a < j < b for a,b in returns):
                call.feeds_return = True
            if w[j] == "=" and j > stmt:
                end = next((k for k in range(j + 1, fn.last) if w[k] == ";"), fn.last)
                if tracked.intersection(w[j + 1 : end]):
                    tracked.add(w[j - 1])
                else:
                    tracked.discard(w[j - 1])
                if not tracked:
                    break


def _arithmetic_helpers(calls):
    """Recognize integer calculations and their wrappers using only local operands."""
    integer = re.compile(r"u?int(?:\d+)?")
    syntax = set("return require assert unchecked ( ) { } ; , + - * / % = == != < > <= >= && || !".split())
    arithmetic = set()
    dependencies = {}
    for fn, sites in calls.items():
        w = fn.src.words
        signature = w[fn.first:fn.body]
        if ("pure" not in signature or fn.modifiers or "returns" not in signature
                or not all(integer.fullmatch(t) or t == "string" for t in fn.params)):
            continue
        result = signature[signature.index("returns") + 2:]
        if not result or not integer.fullmatch(result[0]) or "," in result:
            continue
        if any(c.kind != "internal" or not c.target for c in sites):
            continue
        body = w[fn.body + 1:fn.last]
        # SafeMath multiplication short-circuits on zero. Other branching
        # calculations may choose a business result and remain visible.
        zero_checks = {
            i for i in range(fn.body + 1, fn.last)
            if w[i:i + 2] == ["if", "("] and w[i + 2] in fn.param_names
            and w[i + 3:i + 6] == ["==", "0", ")"]
            and (w[i + 6:i + 9] == ["return", "0", ";"]
                 or w[i + 6:i + 11] == ["{", "return", "0", ";", "}"])
        }
        if not sites and not {"+", "-", "*", "/", "%"}.intersection(body):
            continue
        names = set(fn.param_names)
        if len(result) > 1 and re.fullmatch(_IDENT, result[1]):
            names.add(result[1])
        names.update(name for t, name in zip(body, body[1:])
                     if integer.fullmatch(t) and re.fullmatch(_IDENT, name))
        callees = {c.i for c in sites}
        if all(i in callees or i in zero_checks or t in names or t in syntax or integer.fullmatch(t)
               or t[0].isdigit() or t.startswith(('"', "'"))
               for i, t in enumerate(body, fn.body + 1)):
            dependencies[fn] = {c.target for c in sites}
    # Admit wrappers only once every nested call is known to be arithmetic.
    while additions := {fn for fn, deps in dependencies.items() if fn not in arithmetic and deps <= arithmetic}:
        arithmetic.update(additions)
    return arithmetic


def _erc165_probes(calls):
    """Recognize the low-level query and the standard ERC165 self-check wrapper."""
    leaves = set()
    for fn, sites in calls.items():
        w = fn.src.words
        if (fn.params != ("address", "bytes4") or "view" not in w[fn.first:fn.body]
                or fn.modifiers or len(sites) != 1 or sites[0].name != "staticcall"
                or sites[0].kind != "external_boundary"):
            continue
        body = w[fn.body + 1:fn.last]
        # Limit the query to its arguments, local buffers, and ABI handling.
        permitted = set("bytes memory bool abi encodeWithSelector IERC165 supportsInterface selector "
                        "staticcall gas length if return false decode".split())
        permitted.update(fn.param_names)
        permitted.update(name for t, name in zip(body, body[1:])
                         if t in {"memory", "bool"} and re.fullmatch(_IDENT, name))
        if ("IERC165 . supportsInterface . selector" in " ".join(body)
                and body.count(fn.param_names[0]) == body.count(fn.param_names[1]) == 1
                and all(t in permitted for t in body if re.fullmatch(_IDENT, t))):
            leaves.add(fn)
    probes = leaves.copy()
    for fn, sites in calls.items():
        if (fn.params == ("address",) and fn.name == "supportsERC165" and not fn.modifiers
                and sites and all(c.target in leaves for c in sites)):
            w = fn.src.words
            # Only a conjunction of probes on this account and the two standard IDs.
            permitted = {"return", "&&", "!", "(", ")", ",", ";", "type", "IERC165", ".",
                         "interfaceId", "_INTERFACE_ID_INVALID", "0xffffffff", *fn.param_names,
                         *(c.name for c in sites)}
            if set(w[fn.body + 1:fn.last]) <= permitted:
                probes.add(fn)
    return probes


def _guard_reason(fn, scopes):
    """Identify failing checks over caller identity or contract storage."""
    src, w = fn.src, fn.src.words
    fields = {name for s, owner in scopes for name in s.state_types.get(owner, {})}
    body = w[fn.body+1:fn.last]
    if (any(body[i] == "emit" and body[i+1] in {"Transfer","Approval","ApprovalForAll"}
            for i in range(len(body)-1)) and
        any(w[i] in fields and w[i+1] == "[" and
            any(w[j] in {"=","+=","-="} for j in src.top(i+1,next(
                (k for k in range(i+1,fn.last) if w[k] == ";"),fn.last)))
            for i in range(fn.body+1,fn.last))):
        return "资金或授权记录写入并发出相应事件"
    for i in range(fn.body + 1, fn.last):
        if w[i] not in {"if", "require", "assert"} or w[i + 1] != "(" or i + 1 not in src.pair:
            continue
        end = src.pair[i + 1]
        if w[i] == "if":
            if end + 1 >= fn.last:
                continue
            branch_end = src.pair.get(end + 1, end + 1)
            if "revert" not in w[end + 1 : branch_end + 1]:
                continue
        cond = w[i + 2 : end]
        if any(cond[j : j + 3] == ["msg", ".", "sender"] for j in range(len(cond) - 2)):
            return "校验调用者身份"
        if fields.intersection(cond):
            return "校验合约状态，失败时中止调用"
    return None


def _evidence(case, scene, summaries, disabled, condition_label):
    result = []

    def add(kind, index, label, status, enabled, spans):
        locations = []
        for path, first, last in spans:
            src = scene.sources[path]
            role = (
                "fact"
                if kind == "fact"
                else (
                    "guard_check"
                    if _GUARDS.intersection(src.line_tokens(first, last))
                    else "input_or_context"
                )
            )
            locations.append(dict(file=path, start_line=first, end_line=last, role=role))
        roles = {loc["role"] for loc in locations}
        result.append(
            dict(
                id=f"{kind}:{index}",
                kind=kind,
                index=index,
                label=label,
                status=status,
                role=("guard_check" if "guard_check" in roles else next(iter(roles), "unlocated")),
                enabled=enabled,
                locations=locations,
                unlocated_reason=None if locations else "缺少可核对的同场景源码位置",
            )
        )

    for i, summary in enumerate(summaries):
        span = scene.location(summary["source_ref"])
        add("fact", i, summary["label"], summary["status"], summary["enabled"], [span] if span else [])
    constraints = case.get("path_constraints", [])
    for i, spans in enumerate(_constraint_spans(scene, constraints)):
        add(
            "constraint",
            i,
            condition_label(constraints[i]),
            "DISABLED" if i in disabled else "ENABLED",
            i not in disabled,
            spans,
        )
    return result


def _range(first, last):
    return f"L{first}–L{last}"


class Views:
    def __init__(self, scene, evidence):
        self.scene = scene
        self.evidence = evidence
        self.by_line = defaultdict(list)
        self.seeds = defaultdict(list)
        self.direct_facts = set()
        self.groups = defaultdict(list)
        for item in evidence:
            for loc in item["locations"]:
                src = scene.sources[loc["file"]]
                for n in range(loc["start_line"], loc["end_line"] + 1):
                    hits = src.enclosing(n)
                    fn = hits[0] if len(hits) == 1 else None
                    if item not in self.by_line[src, n]:
                        self.by_line[src, n].append(item)
                    self.groups[src, fn].append(n)
                    if fn:
                        if item["kind"] == "fact":
                            self.direct_facts.add(fn)
                        why = (
                            "含事实 " + item["label"]
                            if item["kind"] == "fact"
                            else f"含路径约束 #{item['index'] + 1}"
                        )
                        if why not in self.seeds[fn]:
                            self.seeds[fn].append(why)

    def line(self, src, n, fn=None):
        items = self.by_line.get((src, n), ())
        code = src.lines[n - 1]
        if fn:
            start = src.offsets[fn.first] - src.line_offsets[n - 1] if n == fn.start_line else 0
            end = src.offsets[fn.last] + 1 - src.line_offsets[n - 1] if n == fn.end_line else len(code)
            if code[end:].strip():
                code = code[:end]
            if code[:start].strip():
                code = code[start:]
        kinds = {e["kind"] for e in items}
        return dict(
            line_no=n,
            code=code,
            in_block_comment_start=src.in_comment[n - 1],
            fact_indices=[e["index"] for e in items if e["kind"] == "fact"],
            constraint_indices=[e["index"] for e in items if e["kind"] == "constraint"],
            evidence_ids=[e["id"] for e in items],
            highlight_kind="mixed" if len(kinds) > 1 else next(iter(kinds), "context"),
            is_context_only=not items,
        )

    def formal(self, nodes, fallback):
        rank = {node["fn_id"]: i for i, node in enumerate(nodes)}

        def position(key):
            src, fn = key
            return rank.get(fn.fn_id if fn else None, len(rank)), src.file, min(self.groups[key])

        groups = []
        for src, fn in sorted(self.groups, key=position):
            lo, hi = (fn.start_line, fn.end_line) if fn else (1, len(src.lines))
            windows = []
            for n in sorted(set(self.groups[src, fn])):
                end = n
                tokens = src.line_tokens(n, n)
                if tokens and tokens[-1] not in {";", "{", "}"}:
                    for m in range(n + 1, min(hi, n + 6) + 1):
                        end = m
                        if any(x in {";", "{", "}"} for x in src.line_tokens(m, m)):
                            break
                a, b = max(lo, n - 2), min(hi, end + 2)
                if fn is None:
                    # An unowned line may border another function. Avoid implying ownership.
                    if src.enclosing(n):
                        a = b = n
                    else:
                        while a < n and any(src.enclosing(k) for k in range(a, n)):
                            a += 1
                        while b > n and any(src.enclosing(k) for k in range(n + 1, b + 1)):
                            b -= 1
                if windows and a <= windows[-1][1] + 1:
                    windows[-1] = windows[-1][0], max(b, windows[-1][1])
                else:
                    windows.append((a, b))
            groups.append(
                dict(
                    file=src.file,
                    rel_path=src.file,
                    owner=fn.owner if fn else None,
                    fn_name=fn.name if fn else None,
                    signature=fn.signature if fn else None,
                    fn_id=fn.fn_id if fn else None,
                    windows=[
                        dict(
                            start_line=a,
                            end_line=b,
                            range_label=_range(a, b),
                            lines=[self.line(src, n, fn) for n in range(a, b + 1)],
                        )
                        for a, b in windows
                    ],
                )
            )
        unlocated = [e["id"] for e in self.evidence if not e["locations"]]
        data = dict(has_real_source=bool(groups), unlocated_evidence_ids=unlocated, groups=groups)
        for kind, plural in (("fact", "facts"), ("constraint", "constraints")):
            items = [e for e in self.evidence if e["kind"] == kind]
            data[f"declared_{plural}_count"] = len(items)
            data[f"located_{plural}_count"] = sum(bool(e["locations"]) for e in items)
        if not self.scene.sources:
            data["synthetic_fallback"] = fallback
        return data

    def functions(self, entry, dynamic, error):
        scene = self.scene
        calls, depths, kinds, parents, reasons = {}, {}, {}, defaultdict(list), defaultdict(list)
        external_roots = []
        external_family = set()

        def visit(root, owner, kind):
            queue = deque([(root, 0, kind)])
            lineage = scene.lineage(owner)
            while queue:
                fn, depth, dispatch = queue.popleft()
                if fn in calls:
                    continue
                if kind == "external_target":
                    external_family.add(fn)
                depths[fn], kinds[fn] = depth, dispatch
                sites = calls[fn] = _calls(scene, fn, lineage)
                _result_uses(fn, sites)
                reasons[fn].extend(self.seeds.get(fn, ()))
                guard = _guard_reason(fn, scene.lineage((fn.src, fn.owner)))
                if guard:
                    reasons[fn].append(guard)
                if fn.kind == "modifier" and _GUARDS.intersection(fn.src.words[fn.body : fn.last]):
                    reasons[fn].append("modifier 守卫")
                for c in sites:
                    if c.target:
                        parents[c.target].append((fn, c))
                        queue.append((c.target, depth + 1, c.kind))
                    if c.kind == "external_boundary" and c.name in _ASSET_OPS:
                        why = f"执行外部资产或授权操作 {c.name}"
                        if why not in reasons[fn]:
                            reasons[fn].append(why)

        if entry:
            visit(entry, dynamic, "entry")
            reasons[entry].insert(0, "入口函数")
            # Correlate external method names with evidence in the target scope.
            # This independent source node is never an edge to a bound instance.
            for frame in scene.frames[1:]:
                location = scene.location(frame["source_ref"])
                if location:
                    src = scene.sources[location[0]]
                    candidates = src.enclosing(location[1])
                    if len(candidates) == 1:
                        target = candidates[0]
                        if target not in calls:
                            visit(target, (src, target.owner), "external_target")
                            external_roots.append(target)
                        reasons[target].append(f"调用帧 {frame['id']}")
            seen_owners = {(f.src, f.owner) for f in self.seeds}
            for caller, sites in ([] if scene.frames else list(calls.items())):
                for c in sites:
                    if c.kind != "external_boundary":
                        continue
                    interface = scene.owner(caller.src, c.receiver_type)
                    signatures = (
                        interface[0].declarations.get((interface[1], c.name), []) if interface else []
                    )
                    roots = [
                        f
                        for owner in seen_owners
                        for f in scene.defs.get((*owner, c.name), ())
                        if owner not in scene.lineage(dynamic)
                        and len(f.params) == len(c.arg_types)
                        and (not signatures or f.params in signatures)
                        and {"public", "external"}.intersection(f.src.words[f.first : f.body])
                    ]
                    if len(roots) == 1 and roots[0] not in calls:
                        target = roots[0]
                        visit(target, (target.src, target.owner), "external_target")
                        external_roots.append(target)
                        reasons[target].append("跨合约调用目标（需实例绑定）")
                        for f in self.seeds:
                            if (f.src, f.owner) == (target.src, target.owner) and f not in calls:
                                visit(f, (f.src, f.owner), "external_target")
                                external_roots.append(f)
                                reasons[f].append("同一跨合约候选目标内的证据（需实例绑定）")

        # Propagate to callers, then include computations whose results feed a
        # selected caller's guard. Cycles reach a fixed point.
        folded = {fn: "纯算术辅助函数，可手动展开"
                  for fn in _arithmetic_helpers(calls) - self.direct_facts}
        folded.update({fn: "深层 ERC165 接口探测，可手动展开"
                       for fn in _erc165_probes(calls) if depths[fn] >= 3 and fn not in self.seeds})
        folded.pop(entry, None)
        selected = {fn for fn in calls if reasons[fn] and fn not in folded}
        queue = deque(fn for fn in calls if fn in selected)
        consumed = set()
        while queue:
            fn = queue.popleft()
            links = [(p, f"通向 {fn.name}") for p, _ in parents[fn] if p not in folded]
            for c in calls[fn]:
                if not c.target or c.target in folded or not (c.relevance or fn in consumed and c.feeds_return):
                    continue
                why = c.relevance or f"向 {fn.name} 提供用于上游判断的返回值"
                if c.target not in consumed:
                    consumed.add(c.target)
                    if c.target in selected:
                        queue.append(c.target)
                links.append((c.target,why))
            for other, why in links:
                if other not in selected:
                    selected.add(other)
                    reasons[other].append(why)
                    queue.append(other)
        boundaries, unresolved, nodes = [], [], []

        def order(fn):
            if fn not in selected:
                return 3
            if fn in external_family:
                return 2
            return 1

        for fn in sorted(calls, key=order):
            targets = defaultdict(list)
            output = []
            for c in calls[fn]:
                target_id = c.target.fn_id if c.target else None
                output.append(
                    dict(
                        call_line=c.line,
                        call_expr=c.expr,
                        callee_id=target_id,
                        callee_name=c.name,
                        dispatch_kind=c.kind,
                        expanded_by_default=c.target in selected,
                        reason=c.relevance or c.reason,
                    )
                )
                if target_id:
                    if target_id not in targets[c.line]:
                        targets[c.line].append(target_id)
                else:
                    item = dict(
                        caller_fn_id=fn.fn_id,
                        call_line=c.line,
                        call_expr=c.expr,
                        target_label=c.label,
                        reason=c.reason,
                    )
                    (boundaries if c.kind == "external_boundary" else unresolved).append(item)
            nodes.append(
                dict(
                    fn_id=fn.fn_id,
                    file=fn.src.file,
                    rel_path=fn.src.file,
                    owner=fn.owner,
                    kind=fn.kind,
                    name=fn.name,
                    signature=fn.signature,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    range_label=_range(fn.start_line, fn.end_line),
                    modifiers_used=fn.modifiers_used,
                    depth=depths[fn],
                    dispatch_kind=kinds[fn],
                    expanded_by_default=fn in selected,
                    reasons=reasons[fn],
                    collapsed_reason=None if fn in selected else folded.get(fn, _FOLD),
                    parent_calls=[
                        dict(caller_fn_id=p.fn_id, call_line=c.line, call_expr=c.expr) for p, c in parents[fn]
                    ],
                    calls=output,
                    lines=[
                        dict(self.line(fn.src, n, fn), call_targets=targets[n])
                        for n in range(fn.start_line, fn.end_line + 1)
                    ],
                )
            )
        return dict(
            has_real_entry=bool(entry),
            entry_id=entry.fn_id if entry else None,
            entry_unresolved_reason=error,
            nodes=nodes,
            external_boundaries=boundaries,
            related_external_targets=[f.fn_id for f in calls if f in external_family and
                                      (f in external_roots or f in self.seeds)],
            unresolved_calls=unresolved,
            stats=dict(
                total_functions=len(nodes),
                expanded_count=len(selected),
                collapsed_count=len(nodes) - len(selected),
                external_count=len(boundaries),
                unresolved_count=len(unresolved),
            ),
        )


def build_views(case, root, summaries, disabled, fallback, condition_label):
    scene = Scene(case, root)
    evidence = _evidence(case, scene, summaries, disabled, condition_label)
    views = Views(scene, evidence)
    entry_case = ({**case, "source_refs": [scene.frames[0]["source_ref"]]}
                  if scene.frames else case)
    functions = views.functions(*scene.entry(entry_case))
    return dict(
        available_modes=["formal", "functions"],
        evidence=evidence,
        formal=views.formal(functions["nodes"], fallback),
        functions=functions,
    )
